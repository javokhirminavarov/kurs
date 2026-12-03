import hashlib
from pathlib import Path

import psycopg
from psycopg.rows import dict_row
from psycopg.types.json import Jsonb

from .config import database_url
from .domain import jsonable


def connect(dsn=None):
    return psycopg.connect(dsn or database_url(), autocommit=True, row_factory=dict_row,
                           connect_timeout=5, options="-c timezone=UTC -c statement_timeout=15000")


def jb(value):
    return Jsonb(jsonable(value))


class SchemaNotReady(RuntimeError):
    pass


def require_schema(dsn=None):
    """Read-only, exact schema compatibility check, including fresh databases.

    Missing, extra or changed migrations fail closed. No DDL is performed.
    Fixed error text avoids leaking connection credentials into startup logs.
    """
    expected = {p.name: hashlib.sha256(p.read_bytes()).hexdigest()
                for p in (Path(__file__).parent / 'migrations').glob('*.sql')}
    try:
        with connect(dsn) as conn:
            actual = {r['version']: r['sha256'] for r in
                      conn.execute('SELECT version,sha256 FROM schema_migrations').fetchall()}
    except psycopg.Error:
        raise SchemaNotReady('database unavailable or schema not ready') from None
    if not expected or actual != expected:
        raise SchemaNotReady('missing or incompatible migrations')
    return max(expected)


def migrate(dsn=None):
    with connect(dsn) as conn, conn.transaction():
        conn.execute("SELECT pg_advisory_xact_lock(700001)")
        conn.execute("CREATE TABLE IF NOT EXISTS schema_migrations (version text PRIMARY KEY, sha256 text NOT NULL, applied_at timestamptz NOT NULL DEFAULT now())")
        for path in sorted((Path(__file__).parent / "migrations").glob("*.sql")):
            body = path.read_bytes()
            checksum = hashlib.sha256(body).hexdigest()
            previous = conn.execute("SELECT sha256 FROM schema_migrations WHERE version=%s", (path.name,)).fetchone()
            if previous:
                if previous["sha256"] != checksum:
                    raise RuntimeError(f"applied migration modified: {path.name}")
                continue
            conn.execute(body.decode("utf-8"))
            conn.execute("INSERT INTO schema_migrations(version,sha256) VALUES (%s,%s)", (path.name, checksum))


def lock_key(source):
    return int.from_bytes(hashlib.sha256(("kurs-source:" + source).encode()).digest()[:8], "big", signed=True)
