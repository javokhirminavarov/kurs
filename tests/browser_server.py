"""Explicit test process, never imported by kurs.api or shipped in frontend assets."""
import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import psycopg
import uvicorn
from kurs.api import create_local_app as create_app
from kurs.auth import AuthConfig
from kurs.db import connect, migrate
from kurs.seed import seed
from kurs.ingest import ingest, fixture_capture
from kurs.messaging import DeliveryConfig

if __name__ == '__main__':
    if os.getenv('GITHUB_ACTIONS') != 'true' and os.getenv('KURS_ALLOW_LOCAL_SERVICES') != '1':
        raise SystemExit('Browser integration runs in isolated GitHub Actions; local services require explicit permission and KURS_ALLOW_LOCAL_SERVICES=1')
    secret = os.environ.get('KURS_BROWSER_TEST_SECRET')
    if not secret:
        raise SystemExit('Run only via playwright.auth.config.ts; ephemeral test secret required')
    (Path(__file__).resolve().parents[1] / '.local/auth-test-api.pid').write_text(str(os.getpid()))
    # Explicitly isolated DB; application KURS_DATABASE_URL cannot redirect this reset.
    root = 'postgresql://kurs:kurs_local@127.0.0.1:56432/'
    database = 'kurs_auth_browser_test'
    with connect(root + 'postgres') as conn:
        if not conn.execute('SELECT 1 FROM pg_database WHERE datname=%s', (database,)).fetchone():
            conn.execute(psycopg.sql.SQL('CREATE DATABASE {}').format(psycopg.sql.Identifier(database)))
    dsn = root + database
    with connect(dsn) as conn:
        conn.execute('DROP SCHEMA public CASCADE')
        conn.execute('CREATE SCHEMA public')
    migrate(dsn); seed(dsn)
    ingest('ofb', 'auth-browser-options', dsn=dsn, capture=fixture_capture('ofb'))
    uvicorn.run(create_app(dsn, AuthConfig(secret, ('http://127.0.0.1:5177',), False),
        DeliveryConfig(webhook_secret=secret,bot_username='kurs_test_bot')),
        host='127.0.0.1', port=8001, access_log=False)
