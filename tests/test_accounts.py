import hashlib
import hmac
import json
from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta
from urllib.parse import urlencode
from uuid import uuid4

import pytest
from fastapi import HTTPException
from fastapi.testclient import TestClient

from kurs.api import create_local_app as create_app
from kurs.auth import AuthConfig, COOKIE, verify_init_data
from kurs.db import connect, migrate
from kurs.domain import utcnow
from kurs.ingest import fixture_capture, ingest

# Deliberately not a real bot credential. Only explicit test app instances receive it.
SECRET = 'isolated-tests-only-not-a-telegram-bot'
ORIGIN = 'http://testserver'
CONFIG = AuthConfig(SECRET, (ORIGIN,), False)


def signed(user=101, secret=SECRET, fields=None):
    values = {'auth_date': str(int(utcnow().timestamp())),
              'user': json.dumps({'id': user, 'first_name': f'Test {user}'}, separators=(',', ':')),
              'query_id': str(uuid4()), **(fields or {})}
    key = hmac.digest(b'WebAppData', secret.encode(), 'sha256')
    values['hash'] = hmac.new(key, '\n'.join(f'{k}={v}' for k, v in sorted(values.items())).encode(), hashlib.sha256).hexdigest()
    return urlencode(values)


def login(dsn, user=101, payload=None):
    client = TestClient(create_app(dsn, CONFIG))
    client.headers.update({'Origin': ORIGIN, 'X-Kurs-Request': '1'})
    result = client.post('/auth/telegram', json={'init_data': payload or signed(user)})
    assert result.status_code == 200, result.text
    me = result.json()
    client.headers.update({'X-CSRF-Token': me['csrf_token'], 'X-Kurs-User': me['user']['id']})
    return client, me


RULE = dict(currency='USD', direction='Sotaman', bank_id=None, operator='gte', target='12000.123456789012345678', recurring=False, paused=False)
PREF = dict(daily_enabled=False, conditional_enabled=False, digest_currencies=['USD', 'EUR', 'RUB'], delivery_time='17:35', timezone='Asia/Tashkent')


def create(client, body=None, key=None):
    return client.post('/notifications/rules', json=body or RULE, headers={'Idempotency-Key': str(key or uuid4())})


def test_signed_payload_validation():
    now = utcnow()
    assert verify_init_data(signed(), SECRET)['telegram_id'] == 101
    # signature is included in bot-token HMAC, unlike the third-party algorithm.
    assert verify_init_data(signed(fields={'signature': 'signed-extra-field'}), SECRET)
    assert verify_init_data(signed(fields={'auth_date': str(int(now.timestamp()) + 29)}), SECRET)
    invalid = [signed().replace('Test', 'Fake'), signed(secret='wrong'), '', 'x',
               signed() + '&auth_date=1', signed() + '&%61uth_date=1', signed() + '&x=%ZZ',
               signed() + '&x=%FF', signed() + '&hash=0', signed() + '&',
               signed(fields={'auth_date': str(int(now.timestamp()) - 301)}),
               signed(fields={'auth_date': str(int(now.timestamp()) + 31)}),
               signed(fields={'auth_date': 'NaN'}), signed(fields={'user': '{}'}),
               signed(fields={'user': '{"id":1,"id":2,"first_name":"X"}'}),
               signed(fields={'user': '[]'}), signed(fields={'user': '{"id":true,"first_name":"X"}'}),
               signed(fields={'user': '{"id":"1","first_name":"X"}'}),
               signed(fields={'user': '{"id":1,"first_name":""}'}),
               signed(fields={'query_id': 'x\nauth_date=1'}), signed(fields={'query_id': ''}),
               signed(fields={'user': '{bad'}), signed(user=-1), signed(user=2**52)]
    for raw in invalid:
        with pytest.raises(HTTPException) as exc:
            verify_init_data(raw, SECRET, now)
        assert exc.value.status_code == 401
    with pytest.raises(HTTPException) as exc:
        verify_init_data(signed(), '')
    assert exc.value.status_code == 503


def test_sessions_replay_rotation_returning_logout_and_expiry(dsn, monkeypatch):
    payload = signed()
    a, me = login(dsn, payload=payload)
    old_cookie = a.cookies.get(COOKIE)
    assert a.get('/auth/me').json()['user'] == me['user']
    assert a.get('/auth/me').headers['cache-control'] == 'no-store'
    assert me['delivery'] == {'status': 'setup_required', 'messaging_permission': 'unverified', 'mode': 'disabled', 'bot_entry_url': None}
    assert create(a).status_code == 201
    # Same valid launch can open again, always as the signed identity.
    b, again = login(dsn, payload=payload)
    assert again['user']['id'] == me['user']['id']
    assert len(b.get('/notifications/rules').json()) == 1
    r = a.post('/auth/telegram', json={'init_data': payload})
    assert r.status_code == 200 and a.cookies.get(COOKIE) != old_cookie
    stolen_old = TestClient(create_app(dsn, CONFIG)); stolen_old.cookies.set(COOKIE, old_cookie)
    assert stolen_old.get('/auth/me').status_code == 401
    assert b.post('/auth/logout').status_code == 204
    assert b.get('/auth/me').status_code == 401
    c, _ = login(dsn, payload=payload)  # documented bounded replay, even after logout
    monkeypatch.setattr('kurs.auth.utcnow', lambda: utcnow() + timedelta(days=8))
    assert c.get('/auth/me').status_code == 401
    assert c.get('/notifications/preferences').status_code == 401
    with connect(dsn) as conn:
        assert conn.execute('SELECT count(*) n FROM users').fetchone()['n'] == 1
        assert all(row['token_hash'] != old_cookie for row in conn.execute('SELECT token_hash FROM sessions'))


def test_csrf_origin_cookies_no_bypass_and_sensitive_errors(dsn):
    anon = TestClient(create_app(dsn, CONFIG))
    for path in ['/auth/me', '/notifications/preferences', '/notifications/rules', '/notifications/options', f'/notifications/rules/{uuid4()}']:
        assert anon.get(path, params={'user_id': 101, 'demo': 1}).status_code == 401
    assert anon.put('/notifications/preferences', json=PREF).status_code == 401
    assert create(anon).status_code == 401
    assert anon.put(f'/notifications/rules/{uuid4()}', json=RULE).status_code == 401
    assert anon.delete(f'/notifications/rules/{uuid4()}').status_code == 401
    assert anon.post('/auth/logout').status_code == 401
    assert anon.post('/auth/telegram', json={'init_data': signed()}).status_code == 403
    a, me = login(dsn)
    assert a.put('/notifications/preferences', json=PREF, headers={'Origin': 'https://evil.invalid'}).status_code == 403
    assert a.put('/notifications/preferences', json=PREF, headers={'X-CSRF-Token': 'bad'}).status_code == 403
    assert a.put('/notifications/preferences', json=PREF, headers={'X-Kurs-User': str(uuid4())}).status_code == 409
    assert a.options('/auth/telegram', headers={'Origin': 'https://evil.invalid', 'Access-Control-Request-Method': 'POST'}).headers.get('access-control-allow-origin') is None
    sensitive = 'DO-NOT-REFLECT-THIS-SECRET'
    response = a.post('/auth/telegram', json={'init_data': {'secret': sensitive}})
    assert response.status_code == 422 and sensitive not in response.text
    production = TestClient(create_app(dsn, AuthConfig(SECRET, (ORIGIN,))))
    response = production.post('/auth/telegram', json={'init_data': signed()}, headers={'Origin': ORIGIN, 'X-Kurs-Request': '1'})
    assert all(s in response.headers['set-cookie'] for s in ['HttpOnly', 'Secure', 'SameSite=strict', 'Max-Age=604800'])
    unavailable = TestClient(create_app(dsn, AuthConfig('', (ORIGIN,))))
    assert unavailable.post('/auth/telegram', json={'init_data': signed()}, headers={'Origin': ORIGIN, 'X-Kurs-Request': '1'}).status_code == 503


def test_live_cookie_outlasts_launch_without_renewing_it(dsn, monkeypatch):
    payload = signed()
    a, original = login(dsn, payload=payload)
    monkeypatch.setattr('kurs.auth.utcnow', lambda: utcnow() + timedelta(minutes=6))
    me = a.get('/auth/me').json()
    assert me['launch_digest'] == hashlib.sha256(payload.encode()).hexdigest()
    assert me['expires_at'] == original['expires_at']
    assert a.post('/auth/telegram', json={'init_data': payload}).status_code == 401
    assert a.get('/notifications/preferences').status_code == 200


def test_preferences_combinations_and_rule_persistence(dsn):
    a, me = login(dsn)
    initial = a.get('/notifications/preferences').json()
    assert not initial['daily_enabled'] and not initial['conditional_enabled']
    assert initial['timezone'] == 'Asia/Tashkent'
    rule = create(a).json()
    for daily, conditional in [(False, False), (True, False), (False, True), (True, True), (False, False)]:
        body = PREF | dict(daily_enabled=daily, conditional_enabled=conditional)
        assert a.put('/notifications/preferences', json=body).status_code == 200
        got = a.get('/notifications/preferences').json()
        assert all(got[k] == v for k, v in body.items())
        assert len(a.get('/notifications/rules').json()) == 1
    assert a.put(f"/notifications/rules/{rule['id']}", json=RULE | {'paused': True}).json()['paused']
    migrate(dsn)
    # New app instance and connections: no in-memory user/settings/session state.
    restarted = TestClient(create_app(dsn, CONFIG)); restarted.cookies.update(a.cookies)
    assert restarted.get('/auth/me').json()['user']['id'] == me['user']['id']
    assert restarted.get('/notifications/preferences').json()['digest_currencies'] == PREF['digest_currencies']
    persisted = restarted.get('/notifications/rules').json()[0]
    assert persisted['paused'] and persisted['target'] == RULE['target']
    for patch in [{'timezone': 'Wrong/Zone'}, {'digest_currencies': []}, {'digest_currencies': ['USD', 'USD']}, {'digest_currencies': ['XYZ']}, {'delivery_time': '24:01'}, {'daily_enabled': 'true'}, {'user_id': me['user']['id']}]:
        assert a.put('/notifications/preferences', json=PREF | patch).status_code == 422


def test_two_user_isolation_all_rule_operations_and_profile_minimization(dsn):
    a, ma = login(dsn, 101); b, mb = login(dsn, 202)
    ra = create(a).json(); rb = create(b, RULE | {'currency': 'EUR'}).json()
    assert [r['id'] for r in a.get('/notifications/rules').json()] == [ra['id']]
    assert [r['id'] for r in b.get('/notifications/rules').json()] == [rb['id']]
    for attacker, victim in [(a, rb), (b, ra)]:
        url = f"/notifications/rules/{victim['id']}"
        assert attacker.get(url).status_code == 404
        assert attacker.put(url, json=RULE).status_code == 404
        assert attacker.put(url, json=RULE | {'paused': True}).status_code == 404
        assert attacker.delete(url).status_code == 404
        assert create(attacker, RULE | {'user_id': victim['id']}).status_code == 422
        assert attacker.put(url, json=RULE | {'user_id': victim['id']}).status_code == 422
    a.put('/notifications/preferences', json=PREF | {'daily_enabled': True})
    assert not b.get('/notifications/preferences').json()['daily_enabled']
    assert a.get('/notifications/rules', headers={'X-Kurs-User': mb['user']['id']}).status_code == 409
    assert a.delete(f"/notifications/rules/{ra['id']}").status_code == 204
    assert len(b.get('/notifications/rules').json()) == 1
    with connect(dsn) as conn:
        columns = {r['column_name'] for r in conn.execute("SELECT column_name FROM information_schema.columns WHERE table_name='users'")}
        assert columns == {'id', 'telegram_id', 'first_name', 'created_at', 'updated_at'}


def test_decimal_validation_supported_banks_and_save_retry(dsn):
    a, _ = login(dsn)
    for value in ['0', '-1', 'NaN', 'Infinity', '1e3', '1.0000000000000000001', '100000000000000000000', '1,25', 1.25]:
        assert create(a, RULE | {'target': value}).status_code == 422
    for value in ['0.000000000000000001', '99999999999999999999.999999999999999999']:
        assert create(a, RULE | {'target': value}).json()['target'] == value
    for patch in [{'currency': 'XYZ'}, {'direction': 'buy'}, {'operator': 'percentage'}, {'bank_id': 'synthetic-a'}, {'created_at': 'yesterday'}]:
        assert create(a, RULE | patch).status_code == 422
    ingest('ofb', 'notification-options', dsn=dsn, capture=fixture_capture('ofb'))
    options = a.get('/notifications/options').json()
    assert options['banks'] and all(not b['id'].startswith('synthetic') for b in options['banks'])
    assert create(a, RULE | {'bank_id': options['banks'][0]['id']}).status_code == 201
    key = str(uuid4())
    with ThreadPoolExecutor(2) as pool:
        results = list(pool.map(lambda _: create(a, key=key), range(2)))
    assert all(r.status_code == 201 for r in results)
    assert results[0].json()['id'] == results[1].json()['id']
    assert create(a, RULE | {'target': '5'}, key).status_code == 409
    rid = results[0].json()['id']
    assert a.delete(f'/notifications/rules/{rid}').status_code == 204
    assert create(a, key=key).status_code == 409
    assert not a.get('/notifications/preferences').json()['conditional_enabled']
