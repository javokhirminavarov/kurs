import os
import socket

import psycopg
import pytest

from kurs.db import connect, migrate
from kurs.seed import seed


@pytest.fixture(autouse=True)
def no_external_network(monkeypatch):
    original = socket.socket.connect

    def local_only(sock, address):
        if isinstance(address, tuple) and address[0] not in ("127.0.0.1", "::1", "localhost"):
            raise AssertionError(f"routine tests cannot contact external sources: {address}")
        return original(sock, address)

    monkeypatch.setattr(socket.socket, "connect", local_only)


@pytest.fixture
def dsn():
    if os.getenv('GITHUB_ACTIONS') != 'true' and os.getenv('KURS_ALLOW_LOCAL_SERVICES') != '1':
        pytest.fail('Database integration runs in isolated GitHub Actions; local execution requires explicit permission and KURS_ALLOW_LOCAL_SERVICES=1')
    value = os.getenv("KURS_TEST_DATABASE_URL", "postgresql://kurs:kurs_local@127.0.0.1:56432/kurs_test")
    # Refuse destructive test reset unless database explicitly ends in _test.
    params = psycopg.conninfo.conninfo_to_dict(value)
    if params.get('host') not in ('127.0.0.1', '::1', 'localhost') or params.get('hostaddr', params.get('host')) not in ('127.0.0.1', '::1', 'localhost'):
        pytest.fail('Database tests require a disposable loopback database, never Railway production')
    if not params.get("dbname", "").endswith("_test"):
        pytest.fail("KURS_TEST_DATABASE_URL database must end in _test")
    with connect(value) as conn:
        conn.execute("DROP SCHEMA public CASCADE")
        conn.execute("CREATE SCHEMA public")
    migrate(value)
    seed(value, synthetic=True)
    return value
