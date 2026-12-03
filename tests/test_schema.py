import threading

import pytest

from kurs.db import connect, migrate, require_schema, SchemaNotReady
from kurs.worker import Worker, wait_for_schema
from kurs.collector import initialize, tick


@pytest.mark.parametrize('state', ['fresh', 'missing', 'future', 'checksum'])
def test_schema_gate_is_read_only_and_fails_closed(dsn, state, caplog):
    with connect(dsn) as conn:
        if state == 'fresh':
            conn.execute('DROP SCHEMA public CASCADE')
            conn.execute('CREATE SCHEMA public')
        elif state == 'missing':
            conn.execute("DELETE FROM schema_migrations WHERE version=(SELECT min(version) FROM schema_migrations)")
        elif state == 'future':
            conn.execute("INSERT INTO schema_migrations(version,sha256) VALUES ('999_future.sql','unknown')")
        else:
            conn.execute("UPDATE schema_migrations SET sha256='changed'")
    with pytest.raises(SchemaNotReady):
        require_schema(dsn)
    worker = Worker(dsn)
    for operation in (worker.tick, worker.schedule, worker.claim):
        with pytest.raises(SchemaNotReady):
            operation()
    with pytest.raises(SchemaNotReady):
        initialize('blocked', ['cbu'], 2, 4500, dsn=dsn)
    with pytest.raises(SchemaNotReady):
        tick('blocked', dsn=dsn)
    assert not wait_for_schema(dsn, threading.Event(), timeout=0)
    assert 'schema_wait_timeout' in caplog.text
    if state == 'fresh':
        with connect(dsn) as conn:
            assert conn.execute("SELECT to_regclass('schema_migrations') AS name").fetchone()['name'] is None


def test_wait_retries_until_api_migrates(dsn, caplog):
    with connect(dsn) as conn:
        conn.execute('DROP SCHEMA public CASCADE')
        conn.execute('CREATE SCHEMA public')

    class MigrationOwner:
        def is_set(self):
            return False

        def wait(self, _seconds):
            migrate(dsn)

    assert wait_for_schema(dsn, MigrationOwner(), timeout=1, interval=0.01)
    assert 'schema_not_ready' in caplog.text
    worker = Worker(dsn)
    worker.tick()
    with connect(dsn) as conn:
        assert conn.execute('SELECT delivery_mode FROM worker_heartbeats').fetchone()['delivery_mode'] == 'disabled'


def test_railway_has_one_migration_owner():
    import json
    from pathlib import Path

    root = Path(__file__).resolve().parent.parent
    api = json.loads((root / 'railway.api.json').read_text())['deploy']
    worker = json.loads((root / 'railway.worker.json').read_text())['deploy']
    assert api['preDeployCommand'] == ['python -m kurs.cli migrate']
    assert api['startCommand'] == 'python -m kurs.hosted'
    assert api['healthcheckPath'] == '/api/ready'
    assert 'preDeployCommand' not in worker
    assert worker['startCommand'] == 'python -m kurs.worker'
