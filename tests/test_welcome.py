"""Formatting is pure; webhook cases use only the isolated CI database."""
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone

import pytest
from fastapi.testclient import TestClient

from kurs.api import create_app
from kurs.db import connect
from kurs.message_format import MINI_APP_ENTRY, WELCOME_TEXT, welcome_response
from kurs.messaging import DeliveryConfig
from test_accounts import CONFIG, login, signed


@pytest.mark.parametrize('code,suffix', [(None, ''), ('notifications', ''), ('bad.code', ''),
                                      ('x' * 65, ''), ('Exact_code-01', '=Exact_code-01')])
def test_welcome_text_and_single_existing_mini_app_button(code, suffix):
    body = welcome_response(101, code)
    assert body['method'] == 'sendMessage' and body['chat_id'] == 101
    assert body['text'] == ('KursXabarga xush kelibsiz!\n\n'
        'Banklarning valyuta sotib olish va sotish kurslarini solishtiring.\n'
        'Har kuni kurslar xulosasini oling yoki kurs siz belgilagan qiymatga yetganda xabar oling.\n\n'
        'Ilovani ochish uchun quyidagi tugmani bosing')
    assert body['reply_markup'] == {'inline_keyboard': [[{'text': 'Kurslarni ko‘rish', 'url': MINI_APP_ENTRY + suffix}]]}
    assert 'parse_mode' not in body


def update(uid, text='/start', tid=101):
    return {'update_id': uid, 'message': {'chat': {'id': tid, 'type': 'private'},
            'from': {'id': tid, 'is_bot': False}, 'date': int(datetime.now(timezone.utc).timestamp()), 'text': text}}


def webhook(dsn):
    client = TestClient(create_app(dsn, CONFIG, DeliveryConfig(webhook_secret='isolated-webhook-secret')))
    client.headers['X-Telegram-Bot-Api-Secret-Token'] = 'isolated-webhook-secret'
    return client


def test_welcome_commits_attribution_then_carries_code_and_deduplicates(dsn):
    client = webhook(dsn)
    body = update(1, '/start Exact_code-01')
    response = client.post('/telegram/webhook', json=body)
    assert response.status_code == 200 and response.json() == welcome_response(101, 'Exact_code-01')
    assert client.post('/telegram/webhook', json=body).json() == {'ok': True, 'outcome': 'duplicate'}
    with connect(dsn) as conn:
        assert conn.execute('SELECT campaign_code FROM acquisition_sources WHERE telegram_id=101').fetchone()['campaign_code'] == 'Exact_code-01'
        assert conn.execute('SELECT count(*) AS n FROM notification_preferences').fetchone()['n'] == 0
        assert conn.execute('SELECT count(*) AS n FROM notification_events').fetchone()['n'] == 0
    login(dsn, 101, signed(101, fields={'start_param': 'Exact_code-01'}))
    for uid, text, code in [(2, '/start later', 'later'), (3, '/start', None),
                            (4, '/start notifications', None), (5, '/start bad.code', None)]:
        assert client.post('/telegram/webhook', json=update(uid, text)).json() == welcome_response(101, code)
    with connect(dsn) as conn:
        assert conn.execute('SELECT campaign_code FROM acquisition_sources WHERE telegram_id=101').fetchone()['campaign_code'] == 'Exact_code-01'
        prefs = conn.execute('SELECT * FROM notification_preferences').fetchone()
        assert not prefs['daily_enabled'] and not prefs['conditional_enabled']
        assert conn.execute('SELECT count(*) AS n FROM notification_enablements').fetchone()['n'] == 0
        assert conn.execute('SELECT status FROM bot_destinations WHERE telegram_id=101').fetchone()['status'] == 'available'
        assert {r['code'] for r in conn.execute('SELECT code FROM campaigns')} == {'Exact_code-01', 'later'}


def test_concurrent_webhook_retries_only_one_welcome_and_private_start_only(dsn):
    def send(_):
        return webhook(dsn).post('/telegram/webhook', json=update(1)).json()
    with ThreadPoolExecutor(max_workers=2) as pool:
        replies = list(pool.map(send, range(2)))
    assert sum(r.get('method') == 'sendMessage' for r in replies) == 1
    assert sum(r.get('outcome') == 'duplicate' for r in replies) == 1
    client = webhook(dsn)
    for uid, text in [(2, '/help'), (3, '/starter')]:
        assert client.post('/telegram/webhook', json=update(uid, text)).json()['outcome'] == 'ignored'
    group = update(4); group['message']['chat']['type'] = 'group'
    assert client.post('/telegram/webhook', json=group).json()['outcome'] == 'ignored'
    assert client.post('/telegram/webhook', json=update(5), headers={'X-Telegram-Bot-Api-Secret-Token': 'wrong'}).status_code == 403
