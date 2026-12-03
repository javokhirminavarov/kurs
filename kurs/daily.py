"""One Railway cron invocation: official collection, public publication, exit."""
import json
import logging
import os
from datetime import datetime, time, timedelta, timezone
from zoneinfo import ZoneInfo

from .adapters import SOURCES
from .bank_adapters import CATALOG
from .db import connect, jb, lock_key, require_schema
from .domain import utcnow
from .ingest import ingest
from .seed import policy, seed
from .snapshots import publish

ZONE = ZoneInfo('Asia/Tashkent')
VERSION = 'daily-public-v1'


def next_check(at):
    local = at.astimezone(ZONE)
    due = datetime.combine(local.date(), time(9), ZONE)
    if due <= local:
        due += timedelta(days=1)
    return due.astimezone(timezone.utc)


def daily_policy(source):
    return policy(source) | dict(
        product='mobile_conversion' if source == 'openbank' else 'retail_exchange_office',
        product_approved=True, unit_approved=True, geography_approved=True,
        distribution='reference_only' if source == 'cbu' else 'public',
        comparable=source != 'openbank', hold_reviews=False,
        freshness_schedule='daily_0900_tashkent', ttl_seconds=88200, poll_seconds=0,
        require_current_date=True, daily_source_date=True,
        calendar_zone_basis='Uzbekistan civil time; original source time and offsets retained',
        authorization='User authorized public accurately collected bank comparisons, 2026-12-03; no bank endorsement claimed')


def configure(dsn=None):
    """Idempotent catalog/policy promotion. Historical policies remain immutable."""
    seed(dsn)
    with connect(dsn) as conn, conn.transaction():
        conn.execute('SELECT pg_advisory_xact_lock(700002)')
        for sid, (_, url) in SOURCES.items():
            inserted = conn.execute('''INSERT INTO source_policies(source_id,version,decision_reason,rules)
                VALUES (%s,%s,%s,%s) ON CONFLICT DO NOTHING RETURNING id''',
                (sid, VERSION, 'Official page/feed reviewed against daily-review evidence. Public publication authorized by owner; permission/endorsement by bank not claimed.', jb(daily_policy(sid)))).fetchone()
            if inserted:
                conn.execute('UPDATE sources SET active_policy_id=%s,url=%s,next_allowed_at=NULL WHERE id=%s',
                             (inserted['id'], url, sid))
            if sid in CATALOG:
                conn.execute('UPDATE banks SET name=%s WHERE id=%s', (CATALOG[sid]['name'], CATALOG[sid]['bank_id']))


def run(dsn=None, *, clock=utcnow, ingest_fn=ingest, publish_fn=publish):
    require_schema(dsn)
    with connect(dsn) as conn:
        key = lock_key('daily-collection')
        if not conn.execute('SELECT pg_try_advisory_lock(%s) AS ok', (key,)).fetchone()['ok']:
            return {'status': 'busy'}
        try:
            configure(dsn)
            day = clock().astimezone(ZONE).date().isoformat()
            results = {}
            for sid in SOURCES:
                try:
                    r = ingest_fn(sid, 'daily:'+day, dsn=dsn, live=True, clock=clock)
                    results[sid] = {'status': r['status'], 'reason': r.get('failure_reason') or r.get('reason')}
                except Exception as exc:
                    # A failed bank cannot prevent publication of the others.
                    results[sid] = {'status': 'failed', 'reason': type(exc).__name__}
                    conn.execute('UPDATE sources SET failure_reason=%s,last_attempt=%s WHERE id=%s',
                                 ('daily_collection:'+type(exc).__name__, clock(), sid))
                print(json.dumps({'source': sid, **results[sid]}), flush=True)
            snapshot = publish_fn('public', dsn, clock=clock)
            return {'status': 'complete', 'snapshot_id': snapshot, 'sources': results,
                    'next_check': next_check(clock()).isoformat()}
        finally:
            conn.execute('SELECT pg_advisory_unlock(%s)', (key,))


def main():
    if not os.getenv('RAILWAY_ENVIRONMENT_ID'):
        raise SystemExit('Daily application runtime belongs on Railway')
    if os.getenv('KURS_ALLOW_LIVE') != '1' or os.getenv('KURS_DELIVERY_MODE', 'disabled') != 'disabled':
        raise SystemExit('Daily job requires live collection opt-in and disabled delivery')
    logging.basicConfig(level=logging.INFO)
    logging.getLogger('httpx').setLevel(logging.WARNING)
    print(json.dumps(run(), default=str), flush=True)


if __name__ == '__main__':
    main()
