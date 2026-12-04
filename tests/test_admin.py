"""Database cases run only against the existing disposable CI database fixture."""
from datetime import datetime, timezone
from uuid import uuid4
from concurrent.futures import ThreadPoolExecutor

import pytest
import psycopg
from fastapi.testclient import TestClient

from kurs.api import create_app
from kurs.analytics import period_bounds, is_admin, statistics, campaign_statistics, event
from kurs.auth import verify_init_data
from kurs.db import connect
from kurs.messaging import handle_update
from test_accounts import login, signed, SECRET, CONFIG, PREF


def post(client, path, body, key=None):
    return client.post(path, json=body, headers={'Idempotency-Key': str(key or uuid4())})


def bot(dsn, tid, uid, payload='spring', membership=None):
    item = {'chat': {'id': tid, 'type': 'private'}, 'from': {'id': tid, 'is_bot': False},
            'date': 1796342400, 'text': '/start ' + payload}
    if membership:
        item.update(old_chat_member={'status': 'kicked' if membership == 'member' else 'member'}, new_chat_member={'status': membership})
    with connect(dsn) as conn, conn.transaction():
        return handle_update(conn, {'update_id': uid, 'my_chat_member' if membership else 'message': item})


def test_tashkent_boundaries_and_fail_closed_allowlist(monkeypatch):
    now = datetime(2026, 12, 3, 19, 0, tzinfo=timezone.utc)
    assert period_bounds(1, now) == (now, now)
    assert period_bounds(7, now)[0] == datetime(2026, 11, 27, 19, tzinfo=timezone.utc)
    assert period_bounds(30, now)[0] == datetime(2026, 11, 4, 19, tzinfo=timezone.utc)
    with pytest.raises(ValueError):
        period_bounds(31, now)
    monkeypatch.setenv('KURS_ADMIN_TELEGRAM_IDS', '101, 202')
    assert is_admin(101) and not is_admin(303)
    for invalid in ('', '101,owner', '0', '101,', str(2**52), '@owner'):
        monkeypatch.setenv('KURS_ADMIN_TELEGRAM_IDS', invalid)
        assert not is_admin(101)
    assert verify_init_data(signed(fields={'start_param': 'spring'}), SECRET)['start_param'] == 'spring'
    with pytest.raises(Exception):
        verify_init_data(signed(fields={'start_param': 'spring'}).replace('spring', 'c_fake'), SECRET)


def test_every_admin_endpoint_checks_server_identity(dsn, monkeypatch):
    monkeypatch.setenv('KURS_ADMIN_TELEGRAM_IDS', '999')
    user, me = login(dsn, 101)
    anonymous = TestClient(create_app(dsn, CONFIG))
    other_id = str(uuid4())
    for client, status in ((anonymous, 401), (user, 403)):
        for method, path, body in [
            ('GET', '/admin/statistics', None), ('GET', '/admin/campaigns', None),
            ('GET', '/admin/conversations', None), ('GET', f'/admin/conversations/{other_id}', None),
            ('POST', f'/admin/conversations/{other_id}/messages', {'body': 'x'}),
            ('POST', f'/admin/conversations/{other_id}/read', {'through_id': 1}),
            ('POST', f'/admin/conversations/{other_id}/resolve', None),
        ]:
            r = client.request(method, path, json=body, headers={'Idempotency-Key': str(uuid4()), 'X-Admin': 'true'})
            assert r.status_code == status, (path, r.text)
    admin, admin_me = login(dsn, 999)
    assert admin_me['is_admin'] and not me['is_admin']
    assert admin.get('/admin/statistics?days=7').status_code == 200
    assert admin.get('/admin/statistics?days=2').status_code == 422
    assert admin.get('/admin/statistics').headers['cache-control'] == 'no-store'
    assert admin.post('/admin/campaigns', json={'code': 'x', 'name': 'x'}).status_code == 405
    assert admin.put('/admin/campaigns/x', json={'code': 'x', 'name': 'x'}).status_code == 404
    monkeypatch.setenv('KURS_ADMIN_TELEGRAM_IDS', '')
    assert admin.get('/admin/statistics').status_code == 403


def test_support_ownership_retries_read_races_resolve_rate_limits(dsn, monkeypatch):
    monkeypatch.setenv('KURS_ADMIN_TELEGRAM_IDS', '999')
    a, am = login(dsn, 101); b, bm = login(dsn, 102); admin, _ = login(dsn, 999)
    key = uuid4(); text = '<img src=x onerror=alert(1)> plain text'
    result = post(a, '/support/messages', {'body': text}, key)
    assert result.status_code == 201
    assert post(a, '/support/messages', {'body': text}, key).json() == result.json()
    assert post(a, '/support/messages', {'body': 'changed'}, key).status_code == 409
    assert post(a, '/support/messages', {'body': 'x', 'user_id': bm['user']['id']}).status_code == 422
    assert b.get('/support/conversation').json()['messages'] == []
    assert b.post('/support/read', json={'through_id': result.json()['id']}).status_code == 404
    assert b.get('/support/conversation', headers={'X-Kurs-User': am['user']['id']}).status_code == 409
    base = '/admin/conversations/' + am['user']['id']
    assert admin.get('/admin/conversations').json()['items'][0]['unread']
    assert admin.post(base+'/read', json={'through_id': result.json()['id']}).status_code == 200
    assert not admin.get('/admin/conversations').json()['items'][0]['unread']
    reply = post(admin, base+'/messages', {'body': 'Reply'}).json()
    assert a.get('/support/unread').json()['unread'] == 1
    second = post(admin, base+'/messages', {'body': 'New reply'}).json()
    assert a.post('/support/read', json={'through_id': reply['id']}).status_code == 200
    assert a.get('/support/unread').json()['unread'] == 1
    assert a.post('/support/read', json={'through_id': second['id'] + 100}).status_code == 404
    assert admin.post(base+'/resolve').status_code == 200
    assert a.get('/support/conversation').json()['conversation']['resolved']
    assert post(a, '/support/messages', {'body': 'More'}).status_code == 201
    assert not a.get('/support/conversation').json()['conversation']['resolved']
    assert post(a, '/support/messages', {'body': 'x'*2001}).status_code == 422
    assert post(a, '/support/messages', {'body': '   '}).status_code == 422
    for _ in range(3):
        assert post(a, '/support/messages', {'body': 'Another'}).status_code == 201
    assert post(a, '/support/messages', {'body': 'Over limit'}).status_code == 429
    with connect(dsn) as conn:
        assert conn.execute("SELECT count(*) AS n FROM interaction_events WHERE kind='support_sent'").fetchone()['n'] == 5
        assert conn.execute("SELECT count(*) AS n FROM notification_events WHERE kind='support_reply'").fetchone()['n'] == 2


def test_support_concurrent_retry_and_pagination(dsn):
    from kurs.admin import send_message, thread
    _, me = login(dsn)
    uid = me['user']['id']; key = uuid4()
    def save(_):
        with connect(dsn) as conn, conn.transaction():
            from uuid import UUID
            return send_message(conn, UUID(uid), UUID(uid), 'same', key, False)
    with ThreadPoolExecutor(max_workers=2) as pool:
        values = list(pool.map(save, range(2)))
    assert values[0] == values[1]
    with connect(dsn) as conn:
        for _ in range(55):
            conn.execute('INSERT INTO support_messages(user_id,sender_id,from_admin,body,request_key) VALUES (%s,%s,false,\'history\',%s)', (uid,uid,uuid4()))
        first = thread(conn, uid)
        second = thread(conn, uid, first['next_before'])
        assert len(first['messages']) == 50 and len(second['messages']) == 6
        assert not set(m['id'] for m in first['messages']) & set(m['id'] for m in second['messages'])


def test_bot_to_app_attribution_first_source_and_retry_dedup(dsn):
    assert bot(dsn, 101, 1) == 'private_start'
    assert bot(dsn, 101, 1) == 'duplicate'
    raw = signed(101)
    a, me = login(dsn, 101, raw)
    login(dsn, 101, raw)
    bot(dsn, 101, 2, 'later')
    login(dsn, 101, signed(101, fields={'start_param': 'later'}))
    login(dsn, 102, signed(102, fields={'start_param': 'bad.code'}))
    login(dsn, 102, signed(102, fields={'start_param': 'spring'}))
    login(dsn, 103)
    bot(dsn, 103, 3)
    bot(dsn, 104, 4, 'bad.code')
    bot(dsn, 104, 5)
    login(dsn, 104)
    bot(dsn, 101, 6, membership='kicked')
    bot(dsn, 101, 7, membership='member')
    with connect(dsn) as conn:
        sources = {r['telegram_id']: r['campaign_code'] for r in conn.execute('SELECT * FROM acquisition_sources')}
        assert sources == {101: 'spring', 102: None, 103: None, 104: None}
        assert conn.execute("SELECT count(*) AS n FROM campaign_arrivals WHERE telegram_id=101 AND channel='app'").fetchone()['n'] == 2
        assert conn.execute("SELECT count(*) AS n FROM interaction_events WHERE user_id=%s AND kind='app_open'", (me['user']['id'],)).fetchone()['n'] == 2
        stats = statistics(conn, 7)
        observed = {r['interaction']: r for r in stats['bot']}
        assert observed['start']['actions'] == 5 and observed['start']['users'] == 3
        assert observed['block']['actions'] == 1 and observed['unblock']['actions'] == 1


def test_automatic_campaigns_exact_codes_reserved_and_organic(dsn):
    with connect(dsn) as conn:
        assert conn.execute('SELECT count(*) AS n FROM campaigns').fetchone()['n'] == 0
    assert bot(dsn, 101, 1, 'c_Exact-01') == 'private_start'
    assert bot(dsn, 101, 1, 'c_Exact-01') == 'duplicate'
    raw = signed(102, fields={'start_param': 'x' * 64})
    login(dsn, 102, raw); login(dsn, 102, raw)
    login(dsn, 103)  # Organic stays organic, including on later tagged visits.
    login(dsn, 103, signed(103, fields={'start_param': 'c_Exact-01'}))
    login(dsn, 104, signed(104, fields={'start_param': 'notifications'}))
    bot(dsn, 105, 2, 'notifications')
    login(dsn, 106, signed(106, fields={'start_param': 'bad.code'}))
    login(dsn, 107, signed(107, fields={'start_param': 'x' * 65}))
    login(dsn, 108, signed(108, fields={'start_param': 'C_Exact-01'}))
    login(dsn, 109, signed(109, fields={'start_param': 'Exact-01'}))
    anonymous = TestClient(create_app(dsn, CONFIG))
    forged = signed(110, fields={'start_param': 'original'}).replace('original', 'forged')
    assert anonymous.post('/auth/telegram', json={'init_data': forged}, headers={'Origin': 'http://testserver', 'X-Kurs-Request': '1'}).status_code == 401
    with connect(dsn) as conn:
        codes = {r['code'] for r in conn.execute('SELECT code FROM campaigns')}
        assert codes == {'c_Exact-01', 'C_Exact-01', 'Exact-01', 'x' * 64}
        sources = {r['telegram_id']: r['campaign_code'] for r in conn.execute('SELECT * FROM acquisition_sources')}
        assert sources[101] == 'c_Exact-01' and sources[102] == 'x' * 64
        assert all(sources[tid] is None for tid in (103, 104, 105, 106, 107))
        report = campaign_statistics(conn, 7, 0)
        rows = {r['code']: r for r in report['items']}
        assert rows['c_Exact-01']['arrivals'] == {'bot': 1, 'app': 1}
        assert rows['c_Exact-01']['returning'] == 1
        assert rows['x' * 64]['arrivals']['app'] == 1
        assert rows['x' * 64]['returning'] == 0  # Retry isn't a return.
        assert report['organic_acquired'] == 4


def test_later_visits_and_notification_conversions_do_not_reassign_acquisition(dsn):
    client, me = login(dsn, 101, signed(101, fields={'start_param': 'first'}))
    login(dsn, 102)  # This user can return through a campaign, but was not acquired by it.
    for _ in range(2):
        login(dsn, 102, signed(102, fields={'start_param': 'first'}))
    bot(dsn, 102, 1, 'first'); bot(dsn, 102, 2, 'first')
    assert client.put('/notifications/preferences', json={**PREF, 'daily_enabled': True}).status_code == 200
    assert client.put('/notifications/preferences', json={**PREF, 'daily_enabled': True}).status_code == 200
    client, _ = login(dsn, 101, signed(101, fields={'start_param': 'later'}))
    assert client.put('/notifications/preferences', json={**PREF, 'daily_enabled': True, 'conditional_enabled': True}).status_code == 200
    assert client.put('/notifications/preferences', json=PREF).status_code == 200
    assert client.put('/notifications/preferences', json={**PREF, 'conditional_enabled': True}).status_code == 200
    login(dsn, 101)  # Untagged launch must not erase first acquisition.
    with connect(dsn) as conn:
        report = {r['code']: r for r in campaign_statistics(conn, 7, 0)['items']}
        assert report['first'] == dict(code='first', acquired=1, returning=1, daily_enabled=1,
                                      conditional_enabled=1, arrivals={'bot': 1, 'app': 2})
        assert report['later'] == dict(code='later', acquired=0, returning=1, daily_enabled=0,
                                      conditional_enabled=0, arrivals={'bot': 0, 'app': 1})
        assert conn.execute('SELECT count(*) AS n FROM notification_enablements WHERE user_id=%s', (me['user']['id'],)).fetchone()['n'] == 2
        assert conn.execute('SELECT campaign_code FROM acquisition_sources WHERE telegram_id=101').fetchone()['campaign_code'] == 'first'


def test_concurrent_unseen_code_and_bot_retries(dsn):
    with ThreadPoolExecutor(max_workers=4) as pool:
        outcomes = list(pool.map(lambda args: bot(dsn, *args, 'automatic'), [(101, 1), (101, 1), (102, 2), (103, 3)]))
    assert outcomes.count('duplicate') == 1
    with connect(dsn) as conn:
        assert conn.execute('SELECT count(*) AS n FROM campaigns').fetchone()['n'] == 1
        assert conn.execute('SELECT count(*) AS n FROM campaign_arrivals').fetchone()['n'] == 3
        row = campaign_statistics(conn, 7, 0)['items'][0]
        assert row['arrivals']['bot'] == 3 and row['returning'] == 0


def test_metrics_cohorts_exclusions_and_timezone(dsn, monkeypatch):
    monkeypatch.setenv('KURS_ADMIN_TELEGRAM_IDS', '999')
    monkeypatch.setenv('KURS_ANALYTICS_TEST_TELEGRAM_IDS', '888')
    people = {}
    for tid in (101, 102, 103, 888, 999):
        _, me = login(dsn, tid, signed(tid, fields={'start_param': 'spring'})); people[tid] = me['user']['id']
    now = datetime(2026, 12, 4, 8, tzinfo=timezone.utc)
    monkeypatch.setattr('kurs.analytics.period_bounds', lambda days: (datetime(2026,12,3,19,tzinfo=timezone.utc), now))
    with connect(dsn) as conn:
        conn.execute('DELETE FROM interaction_events')
        conn.execute("UPDATE users SET created_at='2026-12-03 19:00+00'")
        conn.execute("UPDATE users SET created_at='2026-12-03 18:59:59+00' WHERE telegram_id=103")
        for tid in (101, 103, 888, 999):
            event(conn, people[tid], 'bank_open', uuid4())
        event(conn, people[101], 'bank_open', uuid4())
        conn.execute("UPDATE interaction_events SET created_at='2026-12-04 07:00+00'")
        conn.execute('UPDATE notification_preferences SET daily_enabled=true,conditional_enabled=true')
        stats = statistics(conn, 1)
        assert (stats['new_users'], stats['active_users'], stats['returning_users'], stats['meaningful_users']) == (2, 2, 1, 2)
        assert stats['current_optins'] == {'daily': 3, 'conditional': 3}
        assert stats['features'] == [{'kind': 'bank_open', 'actions': 3, 'users': 2}]
        assert stats['chart'][0]['new_users'] == 2 and stats['chart'][0]['active_users'] == 2
        c = campaign_statistics(conn, 1, 0)['items'][0]
        assert c['code'] == 'spring' and c['acquired'] == 2
        assert c['daily_enabled'] == c['conditional_enabled'] == 0  # Current state is not conversion evidence.
        # End is exclusive; a boundary event must not leak into the selected period.
        conn.execute('UPDATE interaction_events SET created_at=%s', (now,))
        assert statistics(conn, 1)['active_users'] == 0


def test_unknown_bot_start_clears_visit_and_historical_bot_identity_stays_unknown(dsn):
    bot(dsn, 101, 1)
    bot(dsn, 101, 2, 'notifications')
    login(dsn, 101)
    # Simulate the retained pre-tracking bot destination, without invented history.
    with connect(dsn) as conn:
        conn.execute('''INSERT INTO bot_destinations(telegram_id,chat_id,status,evidence,evidence_at,update_id)
            VALUES (102,102,'available','private_start',now()-interval '60 days',100)''')
    bot(dsn, 102, 3)
    login(dsn, 102, signed(102, fields={'start_param': 'spring'}))
    with connect(dsn) as conn:
        assert conn.execute("SELECT count(*) AS n FROM campaign_arrivals WHERE telegram_id=101 AND channel='app'").fetchone()['n'] == 0
        assert conn.execute('SELECT campaign_code FROM acquisition_sources WHERE telegram_id=101').fetchone()['campaign_code'] == 'spring'
        assert conn.execute('SELECT campaign_code FROM acquisition_sources WHERE telegram_id=102').fetchone()['campaign_code'] is None


def test_explicit_events_and_backend_success_only(dsn, monkeypatch):
    client, me = login(dsn)
    key = uuid4()
    for _ in range(2):
        assert post(client, '/analytics/events', {'kind': 'map_open'}, key).status_code == 204
    for kind in ('calculation', 'notification_enabled', 'support_sent', 'app_open', 'random'):
        assert post(client, '/analytics/events', {'kind': kind}).status_code == 422
    assert post(client, '/analytics/events', {'kind': 'map_open', 'location': [1,2]}).status_code == 422
    assert client.put('/notifications/preferences', json={**PREF, 'daily_enabled': True}).status_code == 200
    assert client.put('/notifications/preferences', json={**PREF, 'daily_enabled': True}).status_code == 200
    monkeypatch.setattr('kurs.admin.compare', lambda *a, **kw: {'offers': [1]})
    body = {'currency': 'USD', 'direction': 'Sotaman', 'amount': '100'}
    calc_key = uuid4()
    assert post(client, '/analytics/calculation', body, calc_key).status_code == 200
    assert post(client, '/analytics/calculation', body, calc_key).status_code == 200
    monkeypatch.setattr('kurs.admin.compare', lambda *a, **kw: {'offers': []})
    assert post(client, '/analytics/calculation', body).status_code == 200
    for _ in range(3):
        client.get('/auth/me'); client.get('/notifications/preferences'); client.get('/support/unread')
    with connect(dsn) as conn:
        counts = {r['kind']: r['n'] for r in conn.execute('SELECT kind,count(*) AS n FROM interaction_events GROUP BY kind')}
        assert counts == {'app_open': 1, 'map_open': 1, 'notification_enabled': 1, 'calculation': 1}
    # A missing analytics table cannot roll back a normal successful preference save.
    with connect(dsn) as conn:
        conn.execute('ALTER TABLE interaction_events RENAME TO temporarily_unavailable_events')
    try:
        assert client.put('/notifications/preferences', json={**PREF, 'conditional_enabled': True}).status_code == 200
        assert client.get('/notifications/preferences').json()['conditional_enabled']
        assert post(client, '/support/messages', {'body': 'still works'}).status_code == 201
        assert post(client, '/analytics/events', {'kind': 'map_open'}).status_code == 204
        assert login(dsn, 102)[1]['user']
    finally:
        with connect(dsn) as conn:
            conn.execute('ALTER TABLE temporarily_unavailable_events RENAME TO interaction_events')
