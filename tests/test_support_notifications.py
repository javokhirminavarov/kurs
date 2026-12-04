"""Isolated PostgreSQL fixture and fake transport only; no Telegram messages."""
from concurrent.futures import ThreadPoolExecutor
from dataclasses import replace
from datetime import timedelta
from uuid import UUID, uuid4

import pytest
from fastapi.testclient import TestClient

from kurs.admin import send_message
from kurs.api import create_app
from kurs.db import connect
from kurs.domain import utcnow
from kurs.message_format import support_reply_payload
from kurs.transport import FakeTransport, SendResult
from kurs.worker import Worker, enqueue
from test_accounts import CONFIG, PREF, login, signed
from test_admin import post, bot
from test_delivery import CFG, Clock, rows, start


def setup(dsn, monkeypatch, *, permission=True, results=None, mode='live'):
    monkeypatch.setenv('KURS_ADMIN_TELEGRAM_IDS', '999')
    user, me = login(dsn, 101)
    other, _ = login(dsn, 102)
    admin, adm = login(dsn, 999)
    assert user.put('/notifications/preferences', json=PREF).status_code == 200
    post(user, '/support/messages', {'body': 'Private question'})
    clock = Clock(); clock.now = utcnow()
    monkeypatch.setattr('kurs.admin.utcnow', clock)
    if permission:
        start(dsn, clock)
    fake = FakeTransport(results)
    worker = Worker(dsn, replace(CFG, mode=mode), fake, clock=clock)
    base = '/admin/conversations/' + me['user']['id']
    return user, other, admin, me, adm, base, clock, worker, fake


def test_support_notice_has_no_content_or_access_credential():
    payload = support_reply_payload()
    assert payload == {'text': 'Xabaringizga admin javob berdi.\n\nJavobni o‘qish uchun quyidagi tugmani bosing.',
                       'reply_markup': {'inline_keyboard': [[{'text': 'Javobni ko‘rish',
                           'url': 'https://t.me/KursXabar_bot?startapp=support'}]]}}


def test_atomic_concurrent_save_dedup_owner_delivery_and_read(dsn, monkeypatch):
    user, other, admin, me, adm, base, clock, worker, fake = setup(dsn, monkeypatch)
    key = uuid4()
    def save(_):
        with connect(dsn) as conn, conn.transaction():
            return send_message(conn, UUID(me['user']['id']), UUID(adm['user']['id']), 'Private admin answer', key, True)
    with ThreadPoolExecutor(max_workers=2) as pool:
        first, second = list(pool.map(save, range(2)))
    assert first == second
    assert post(admin, base+'/messages', {'body': 'Private admin answer'}, key).json() == first
    assert post(admin, base+'/messages', {'body': 'Different answer'}, key).status_code == 409
    events = rows(dsn, 'notification_events')
    assert len(events) == len(rows(dsn, 'notification_outbox')) == 1
    e = events[0]
    assert e['support_reply_id'] == first['id'] and str(e['user_id']) == me['user']['id']
    with connect(dsn) as conn:
        assert enqueue(conn, user_id=e['user_id'], kind='support_reply', key='another-key',
                       support_reply_id=first['id'], payload=e['payload'], now=clock(),
                       expiry=e['expires_at'], mode='public') is None
    # Edit digest settings after enqueue; support does not cancel or move them.
    preferences = PREF | {'delivery_time': '19:13', 'digest_currencies': ['EUR']}
    user.put('/notifications/preferences', json=preferences)
    before = user.get('/notifications/preferences').json()
    worker.tick(); worker.tick()
    assert fake.calls == [(101, support_reply_payload()['text'])]
    assert fake.options[0]['reply_markup'] == support_reply_payload()['reply_markup']
    assert user.get('/notifications/preferences').json() == before
    assert user.get('/support/unread').json()['unread'] == 1
    assert other.get('/support/conversation?tgWebAppStartParam=support').json()['messages'] == []
    assert other.post('/support/read', json={'through_id': first['id']}).status_code == 404
    thread = admin.get(base).json()
    assert thread['messages'][-1]['notification']['status'] == 'delivered'
    assert thread['messages'][-1]['unread'] is True
    user.get('/support/conversation')  # Fetching or delivering is not a read receipt.
    assert user.get('/support/unread').json()['unread'] == 1
    user.post('/support/read', json={'through_id': first['id']})
    assert user.get('/support/unread').json()['unread'] == 0
    anonymous = TestClient(create_app(dsn, CONFIG))
    assert anonymous.get('/support/conversation?tgWebAppStartParam=support').status_code == 401
    assert anonymous.post('/support/read', json={'through_id': first['id']}).status_code == 401
    forged = signed(101, fields={'start_param': 'campaign'}).replace('campaign', 'support')
    assert anonymous.post('/auth/telegram', json={'init_data': forged}, headers={'Origin': 'http://testserver', 'X-Kurs-Request': '1'}).status_code == 401


@pytest.mark.parametrize('result,expected', [
    (SendResult('failed', 'blocked'), 'failed'),
    (SendResult('failed', 'bad_request'), 'failed'),
    (SendResult('failed', 'bot_credentials_rejected'), 'failed'),
    (SendResult('uncertain', 'acknowledgment_unknown'), 'uncertain'),
    (SendResult('retry', 'rate_limited', retry_after=120), 'retry'),
    (SendResult('retry', 'connection_not_established'), 'retry'),
])
def test_failures_preserve_reply_and_safe_retries(dsn, monkeypatch, result, expected):
    user, _, admin, _, _, base, clock, worker, fake = setup(dsn, monkeypatch, results=[result])
    reply = post(admin, base+'/messages', {'body': 'Saved despite delivery failure'}).json()
    worker.deliver_one()
    assert rows(dsn, 'notification_outbox')[0]['status'] == expected
    assert admin.get(base).json()['messages'][-1]['notification']['status'] == expected
    assert user.get('/support/conversation').json()['messages'][-1]['body'] == 'Saved despite delivery failure'
    assert user.get('/support/unread').json()['unread'] == 1
    assert not worker.deliver_one()
    if expected == 'retry':
        clock.advance(121); worker.deliver_one()
        assert len(fake.calls) == 2
        assert rows(dsn, 'notification_events')[0]['status'] == 'delivered'
    else:
        clock.advance(121); worker.recover(); worker.deliver_one()
        assert len(fake.calls) == 1
    assert rows(dsn, 'notification_events')[0]['support_reply_id'] == reply['id']


@pytest.mark.parametrize('permission_event', ['start', 'write_access_allowed'])
def test_permission_wait_start_and_expiry(dsn, monkeypatch, permission_event):
    user, _, admin, _, _, base, clock, worker, fake = setup(dsn, monkeypatch, permission=False)
    post(admin, base+'/messages', {'body': 'Waiting for permission'})
    worker.deliver_one()
    job = rows(dsn, 'notification_outbox')[0]
    assert job['status'] == 'retry' and job['attempts'] == 0
    assert job['last_reason'] == 'bot_messaging_unavailable' and not fake.calls
    clock.advance(61)
    if permission_event == 'start':
        start(dsn, clock)
    else:
        from kurs.messaging import handle_update
        with connect(dsn) as conn, conn.transaction():
            handle_update(conn, {'update_id': 1, 'message': {'chat': {'id': 101, 'type': 'private'},
                'from': {'id': 101, 'is_bot': False}, 'date': int(clock().timestamp()), 'write_access_allowed': {}}})
    worker.deliver_one()
    assert len(fake.calls) == 1
    post(admin, base+'/messages', {'body': 'Expired notification, durable reply'})
    clock.advance(8*86400); worker.suppress()
    assert sorted(r['status'] for r in rows(dsn, 'notification_events')) == ['cancelled', 'delivered']
    assert user.get('/support/unread').json()['unread'] == 2


def test_disabled_blocked_and_retry_limit(dsn, monkeypatch):
    user, _, admin, _, _, base, clock, worker, fake = setup(dsn, monkeypatch, mode='disabled')
    post(admin, base+'/messages', {'body': 'Durable disabled queue'})
    worker.tick()
    assert not fake.calls and rows(dsn, 'notification_outbox')[0]['status'] == 'pending'
    start(dsn, clock, uid=2, blocked=True); worker.suppress()
    assert rows(dsn, 'notification_events')[0]['reason'] == 'bot_blocked_or_unreachable'
    clock.advance(); start(dsn, clock, uid=3)
    post(admin, base+'/messages', {'body': 'Bounded retries'})
    worker.config = replace(CFG, max_attempts=1)
    fake.results = [SendResult('retry', 'telegram_unavailable')]
    worker.deliver_one()
    assert any(e['reason'] == 'retry_limit' for e in rows(dsn, 'notification_events'))
    assert user.get('/support/unread').json()['unread'] == 2


def test_worker_restart_claim_and_send_intent(dsn, monkeypatch):
    _, _, admin, _, _, base, clock, worker, fake = setup(dsn, monkeypatch)
    post(admin, base+'/messages', {'body': 'Restart safe'})
    worker.claim(); clock.advance(61); worker.recover()
    claim = worker.claim()
    assert worker.prepare(claim)
    clock.advance(61)
    restarted = Worker(dsn, CFG, fake, clock=clock)
    restarted.recover(); restarted.deliver_one()
    assert rows(dsn, 'notification_events')[0]['status'] == 'uncertain'
    assert not fake.calls  # Never resend after a committed send intent.


def test_support_navigation_never_creates_or_inherits_campaign(dsn):
    bot(dsn, 101, 1, 'an-ad')
    login(dsn, 101, signed(101, fields={'start_param': 'support'}))
    login(dsn, 102, signed(102, fields={'start_param': 'support'}))
    bot(dsn, 103, 2, 'support')
    with connect(dsn) as conn:
        assert [r['code'] for r in conn.execute('SELECT code FROM campaigns')] == ['an-ad']
        assert conn.execute("SELECT count(*) AS n FROM campaign_arrivals WHERE channel='app'").fetchone()['n'] == 0


def test_reading_newer_reply_does_not_acknowledge_unseen_earlier_reply(dsn, monkeypatch):
    user, _, admin, _, _, base, _, _, _ = setup(dsn, monkeypatch)
    earlier = post(admin, base+'/messages', {'body': 'Earlier, offscreen'}).json()['id']
    newer = post(admin, base+'/messages', {'body': 'Newer, visible'}).json()['id']
    assert user.post('/support/read', json={'through_id': newer}).status_code == 200
    thread = user.get('/support/conversation').json()
    assert {m['id'] for m in thread['messages'] if m['unread']} == {earlier}
    assert user.get('/support/unread').json()['unread'] == 1
    assert user.post('/support/read', json={'through_id': earlier}).status_code == 200
    assert user.get('/support/unread').json()['unread'] == 0
