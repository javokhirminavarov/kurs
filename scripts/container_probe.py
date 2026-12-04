"""Runs INSIDE the built image, on an internal Docker network without Internet.

Only docker_smoke.py supplies this script and its disposable *_test database.
No production credentials, live collection or Telegram calls are needed.
"""
import importlib.metadata
import json
import os
from pathlib import Path
import re
import time

import httpx

from kurs.db import connect, require_schema

DSN = os.environ['KURS_DATABASE_URL']
assert DSN.endswith('/kurs_container_test')
BASE = 'http://api:8765'
phase = os.environ['SMOKE_PHASE']


def request(path, expected=200, **kwargs):
    response = httpx.request(kwargs.pop('method', 'GET'), BASE + path, timeout=10, **kwargs)
    assert response.status_code == expected, (path, response.status_code, response.text)
    return response


def wait_ready(expected):
    for _ in range(60):
        try:
            response = httpx.get(BASE + '/api/ready', timeout=2)
            if response.status_code == expected:
                return
        except httpx.TransportError:
            pass
        time.sleep(0.5)
    raise AssertionError(f'API never returned readiness {expected}')


def ledger(conn):
    return conn.execute('SELECT version,sha256,applied_at::text FROM schema_migrations ORDER BY version').fetchall()


def boundary(ids=None):
    for mode in ('research', 'synthetic'):
        for path in ('/compare?currency=USD&amount=1&', '/currencies?', '/snapshots/latest?'):
            request('/api' + path + 'mode=' + mode, 422)
        if ids:
            request(f'/api/snapshots/{ids[mode]}?mode={mode}', 422)
            for suffix in ('', '&mode=public'):
                request(f'/api/snapshots/{ids[mode]}?{suffix}', 404)
                request(f'/api/compare?currency=USD&amount=1&snapshot_id={ids[mode]}{suffix}', 404)
    for path in ('/sources/ofb/history', '/sources/ofb/runs', '/reports/pilot',
                 '/docs', '/docs/oauth2-redirect', '/redoc', '/openapi.json'):
        request('/api' + path, 404)
    for path in ('/docs', '/redoc', '/openapi.json'):
        request(path, 404)
    request('/api/auth/me', 401)
    request('/api/notifications/preferences', 401)
    request('/api/notifications/rules', 401)
    request('/api/auth/telegram', 503, method='POST', json={'init_data': 'invalid'},
            headers={'Origin': 'https://smoke.invalid', 'X-Kurs-Request': '1'})
    request('/api/telegram/webhook', 403, method='POST', json={'update_id': 1})


assert os.getuid() != 0
assert os.environ.get('KURS_DELIVERY_MODE') == 'disabled'
assert os.environ.get('KURS_ALLOW_LIVE') == '0'
assert not os.environ.get('KURS_TELEGRAM_BOT_TOKEN')
assert not os.environ.get('KURS_TELEGRAM_WEBHOOK_SECRET')
files = importlib.metadata.files('kurs-core')
assert any(str(p).endswith('kurs/migrations/011_support_reply_notifications.sql') for p in files)
assert len(list(Path('/app/kurs/migrations').glob('*.sql'))) == 11
assert Path('/app/frontend/dist-connected/index.html').is_file()

if phase == 'before':
    wait_ready(503)
    request('/api/health')
    with connect(DSN) as conn:
        assert conn.execute("SELECT to_regclass('schema_migrations') AS name").fetchone()['name'] is None
    print('PASS: non-root image, installed package/migrations/assets, configured PORT, clean DB readiness=503')

elif phase == 'after':
    wait_ready(200)
    require_schema(DSN)
    with connect(DSN) as conn:
        for table in ('users', 'observations', 'sources', 'branches', 'ingestion_runs', 'delivery_attempts'):
            assert conn.execute(f'SELECT count(*) AS n FROM {table}').fetchone()['n'] == 0
        conn.execute('CREATE TABLE smoke_evidence (id int PRIMARY KEY, payload jsonb NOT NULL)')
        from kurs.db import jb
        conn.execute('INSERT INTO smoke_evidence VALUES (1,%s)', (jb(ledger(conn)),))
    html = request('/').text
    assets = re.findall(r'(?:src|href)="(/assets/[^\"]+)"', html)
    assert assets
    javascript = ''
    assets = sorted(set(assets) | {'/assets/' + p.name for p in Path('/app/frontend/dist-connected/assets').iterdir()})
    for asset in assets:
        body = request(asset).text
        if asset.endswith('.js'):
            javascript += body
    assert '/api' in javascript and '/compare' in javascript
    # The connected UI has a synthetic label formatter for explicit local use;
    # that string is not embedded fixture data. Check actual fixture IDs instead.
    assert 'synthetic-a' not in javascript
    request('/api/sources')
    request('/api/reference-rates')
    assert request('/api/branches').json()['records'] == []
    boundary()
    # Offline fixtures are deliberately loaded only AFTER proving clean startup.
    from kurs.seed import seed
    from kurs.ingest import demo
    from kurs.snapshots import publish
    seed(DSN, synthetic=True)
    demo(DSN)
    ids = {mode: publish(mode, DSN) for mode in ('public', 'research', 'synthetic')}
    with connect(DSN) as conn:
        conn.execute('INSERT INTO smoke_evidence VALUES (2,%s)', (jb(ids),))
    boundary(ids)
    assert request('/api/snapshots/latest').json()['observations'] == []
    assert request('/api/currencies').json()['currencies'] == []
    assert request('/api/compare?currency=USD&amount=1').json()['offers'] == []
    sources = request('/api/sources').json()['sources']
    assert [s['id'] for s in sources] == ['cbu']
    assert set(sources[0]) == {'id', 'bank_id', 'url', 'kind'}
    print('PASS: same-origin assets/API, public browsing without token, auth/webhook fail closed, hosted restrictions and ID bypasses')

elif phase == 'restart':
    wait_ready(200)
    with connect(DSN) as conn:
        assert ledger(conn) == conn.execute('SELECT payload FROM smoke_evidence WHERE id=1').fetchone()['payload']
        ids = conn.execute('SELECT payload FROM smoke_evidence WHERE id=2').fetchone()['payload']
        assert request('/api/snapshots/latest').json()['id'] == ids['public']
        heartbeats = conn.execute('SELECT status,delivery_mode FROM worker_heartbeats').fetchall()
        assert any(r['status'] == 'running' and r['delivery_mode'] == 'disabled' for r in heartbeats)
        assert conn.execute('SELECT count(*) AS n FROM delivery_attempts').fetchone()['n'] == 0
        assert conn.execute('SELECT count(*) AS n FROM users').fetchone()['n'] == 0
        assert conn.execute("SELECT count(*) AS n FROM ingestion_runs WHERE mode <> 'synthetic'").fetchone()['n'] == 0
    boundary(ids)
    print('PASS: database survives app restart, worker heartbeat disabled, migration ledger unchanged, zero delivery/live collection')
else:
    raise AssertionError('unknown smoke phase')
