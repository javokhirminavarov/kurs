"""Public boundary tests use isolated PostgreSQL and captured/offline fixtures."""
import json

import pytest
from fastapi.testclient import TestClient

from kurs.api import create_app, create_local_app
from kurs.branches import import_branches
from kurs.db import connect, jb
from kurs.hosted import create_hosted_app
from kurs.ingest import demo, fixture_capture, ingest
from kurs.snapshots import publish


@pytest.fixture
def hosted(dsn, tmp_path):
    demo(dsn)
    for source in ('cbu', 'ofb', 'infinbank', 'kapitalbank'):
        ingest(source, 'hosted-test', dsn=dsn, capture=fixture_capture(source))
    import_branches(dsn)
    ids = {mode: publish(mode, dsn) for mode in ('public', 'research', 'synthetic')}
    (tmp_path / 'index.html').write_text('<html>KursXabar</html>')
    return TestClient(create_hosted_app(tmp_path, dsn=dsn)), ids


@pytest.mark.parametrize('mode', ['research', 'synthetic'])
@pytest.mark.parametrize('endpoint', ['/compare?currency=USD&amount=1&', '/currencies?', '/snapshots/latest?'])
def test_hosted_rejects_modes(hosted, mode, endpoint):
    client, ids = hosted
    assert client.get('/api' + endpoint + 'mode=' + mode).status_code == 422
    assert client.get(f'/api/snapshots/{ids[mode]}?mode={mode}').status_code == 422


@pytest.mark.parametrize('mode', ['research', 'synthetic'])
@pytest.mark.parametrize('query', ['', '&mode=public'])
def test_snapshot_id_cannot_bypass_public_mode(hosted, mode, query):
    client, ids = hosted
    assert client.get(f'/api/snapshots/{ids[mode]}?{query}').status_code == 404
    assert client.get(f'/api/compare?currency=USD&amount=1&snapshot_id={ids[mode]}{query}').status_code == 404


def test_omitted_mode_and_public_projection(hosted):
    client, ids = hosted
    for suffix in ('', '?mode=public'):
        snap = client.get('/api/snapshots/latest' + suffix).json()
        assert snap['id'] == ids['public'] and snap['data_kind'] == 'public'
        assert snap['observations'] == [] and 'source_policies' not in snap
        assert client.get('/api/currencies' + suffix).json()['currencies'] == []
    result = client.get('/api/compare?currency=USD&amount=1').json()
    assert result['offers'] == [] and result['coverage'] == dict(eligible_banks=0, covered_sources=0, excluded=[])
    assert result['source_health'] == {'failed_sources': []}
    sources = client.get('/api/sources').json()['sources']
    assert len(sources) == 1 and sources[0]['id'] == 'cbu'
    assert set(sources[0]) == {'id', 'bank_id', 'url', 'kind'}
    for query in ('', '?city=Tashkent&bank=cbu-69', '?mode=research&exposure=local'):
        assert client.get('/api/branches' + query).json() == {'data_kind': 'public', 'records': []}
    assert len(client.get('/api/reference-rates').json()['rates']) == 74
    assert client.get('/api/ready').status_code == 200


def test_internal_routes_and_mounted_docs_absent(hosted):
    client, _ = hosted
    for path in ('/sources/ofb/runs', '/sources/ofb/history', '/reports/pilot',
                 '/docs', '/docs/oauth2-redirect', '/redoc', '/openapi.json'):
        assert client.get('/api' + path).status_code == 404
    for path in ('/docs', '/redoc', '/openapi.json'):
        assert client.get(path).status_code == 404


def test_default_is_public_and_local_requires_explicit_factory(hosted, dsn):
    _, ids = hosted
    default = TestClient(create_app(dsn))
    assert default.get('/snapshots/latest?mode=research').status_code == 422
    assert default.get('/reports/pilot').status_code == 404
    local = TestClient(create_local_app(dsn))
    for mode in ('research', 'synthetic'):
        assert local.get(f'/snapshots/{ids[mode]}?mode={mode}').status_code == 200
    assert local.get('/reports/pilot').status_code == 200
    assert local.get('/openapi.json').status_code == 200
    with pytest.raises(ValueError):
        create_app(exposure='typo')


def test_frozen_and_current_approval_required(hosted, dsn):
    # Test-only policy change, confined to the _test database by the fixture.
    client, ids = hosted
    with connect(dsn) as conn:
        original = conn.execute("SELECT active_policy_id FROM sources WHERE id='ofb'").fetchone()['active_policy_id']
        rules = conn.execute('SELECT rules FROM source_policies WHERE id=%s', (original,)).fetchone()['rules']
        rules.update(distribution='public', product_approved=True, unit_approved=True, geography_approved=True)
        approved = conn.execute("INSERT INTO source_policies(source_id,version,decision_reason,rules) VALUES ('ofb','test-only','isolated test',%s) RETURNING id", (jb(rules),)).fetchone()['id']
        conn.execute("UPDATE sources SET active_policy_id=%s WHERE id='ofb'", (approved,))
    # Old snapshot's research policy cannot be retroactively approved.
    assert client.get(f"/api/snapshots/{ids['public']}").json()['observations'] == []
    approved_id = publish('public', dsn)
    data = client.get(f'/api/snapshots/{approved_id}').json()
    assert data['observations'] and all(q['source_id'] == 'ofb' for q in data['observations'])
    assert not any(key in json.dumps(data) for key in ('original', 'source_metadata', 'body_hash', 'frozen_reasons', 'decision_reason'))
    with connect(dsn) as conn:
        conn.execute("UPDATE sources SET active_policy_id=%s WHERE id='ofb'", (original,))
    assert client.get(f'/api/snapshots/{approved_id}').json()['observations'] == []
    assert client.get(f'/api/compare?currency=USD&amount=1&snapshot_id={approved_id}').json()['coverage']['covered_sources'] == 0


def test_hosted_keeps_auth_ownership_and_safe_options(hosted, dsn, tmp_path):
    from uuid import uuid4
    from test_accounts import CONFIG, ORIGIN, PREF, RULE, signed

    app = create_hosted_app(tmp_path, dsn=dsn, auth_config=CONFIG)
    clients = []
    for user in (101, 202):
        client = TestClient(app)
        client.headers.update({'Origin': ORIGIN, 'X-Kurs-Request': '1'})
        login = client.post('/api/auth/telegram', json={'init_data': signed(user)})
        assert login.status_code == 200
        identity = login.json()
        client.headers.update({'X-CSRF-Token': identity['csrf_token'], 'X-Kurs-User': identity['user']['id']})
        clients.append(client)
    a, b = clients
    assert a.get('/api/notifications/options').json()['banks'] == []
    assert a.put('/api/notifications/preferences', json=PREF).status_code == 200
    created = a.post('/api/notifications/rules', json=RULE, headers={'Idempotency-Key': str(uuid4())})
    assert created.status_code == 201
    path = '/api/notifications/rules/' + created.json()['id']
    assert b.get(path).status_code == b.put(path, json=RULE).status_code == b.delete(path).status_code == 404
    assert a.put(path, json=RULE | {'paused': True}).json()['paused'] is True
    assert a.delete(path).status_code == 204
    assert a.get('/api/auth/me').headers['cache-control'] == 'no-store'
