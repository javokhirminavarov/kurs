"""Explicit, bounded Railway collection. No migrations, fixtures or messaging."""
import argparse
import json
import logging
import os
import re
import signal
import threading
import time
from datetime import timedelta

from .adapters import SOURCES
from .db import connect, lock_key, require_schema, SchemaNotReady
from .domain import utcnow
from .ingest import ingest
from .snapshots import publish

LOG = logging.getLogger('kurs.collector')
# Floors are safety limits, independent of any future policy edits.
MIN_INTERVALS = dict(cbu=3600, kapitalbank=300, infinbank=600, ofb=600)


def initialize(pilot, sources, cycles, seconds, *, dsn=None, clock=utcnow):
    require_schema(dsn)
    sources = sorted(sources)
    if (not re.fullmatch(r'[a-zA-Z0-9_-]{1,80}', pilot) or not sources
            or len(sources) != len(set(sources)) or not set(sources) <= SOURCES.keys()
            or not 1 <= cycles <= 12 or not 1 <= seconds <= 86400):
        raise ValueError('invalid explicit pilot bounds/allowlist')
    now = clock()
    with connect(dsn) as c, c.transaction():
        c.execute('SELECT pg_advisory_xact_lock(%s)', (lock_key('pilot-init:'+pilot),))
        old = c.execute('SELECT * FROM collection_pilots WHERE id=%s', (pilot,)).fetchone()
        if old:
            if old['sources'] != sources or old['cycles'] != cycles or (old['deadline']-old['started_at']).total_seconds() != seconds:
                raise ValueError('pilot ID already has different immutable bounds')
            return
        rows = c.execute('''SELECT s.id,s.url,p.rules FROM sources s JOIN source_policies p ON p.id=s.active_policy_id
            WHERE s.id=ANY(%s) AND NOT s.synthetic''', (sources,)).fetchall()
        if len(rows) != len(sources) or any(r['url'] != SOURCES[r['id']][1] for r in rows):
            raise ValueError('catalog missing or source URL requires review')
        c.execute('''INSERT INTO collection_pilots(id,sources,cycles,started_at,deadline,heartbeat_at,service,revision)
            VALUES (%s,%s,%s,%s,%s,%s,%s,%s)''',
            (pilot,sources,cycles,now,now+timedelta(seconds=seconds),now,
             os.getenv('RAILWAY_SERVICE_NAME'),os.getenv('RAILWAY_GIT_COMMIT_SHA')))
        for r in rows:
            interval = max(MIN_INTERVALS.get(r['id'], 86400), int(r['rules']['poll_seconds']))
            c.execute('INSERT INTO collection_schedule(pilot_id,source_id,interval_seconds,due_at) VALUES (%s,%s,%s,%s)',
                      (pilot,r['id'],interval,now))


def tick(pilot, *, dsn=None, clock=utcnow, stop=None, ingest_fn=ingest, publish_fn=publish):
    require_schema(dsn)
    with connect(dsn) as c:
        # Serialize a pilot, including its ingestion/publication recovery across replicas.
        key = lock_key('collector:'+pilot)
        if not c.execute('SELECT pg_try_advisory_lock(%s) AS ok', (key,)).fetchone()['ok']:
            return 'busy'
        try:
            p = c.execute('SELECT * FROM collection_pilots WHERE id=%s', (pilot,)).fetchone()
            if not p:
                raise ValueError('unknown pilot')
            if p['status'] != 'running':
                return p['status']
            def beat(error=None):
                c.execute('UPDATE collection_pilots SET heartbeat_at=%s,last_error=%s WHERE id=%s', (clock(),error,pilot))
            beat()
            schedules = c.execute('SELECT * FROM collection_schedule WHERE pilot_id=%s ORDER BY source_id', (pilot,)).fetchall()
            for s in schedules:
                now = clock()
                if (stop and stop.is_set()) or now >= p['deadline']:
                    break
                if s['completed_cycles'] >= p['cycles'] or now < s['due_at']:
                    continue
                source = s['source_id']
                # Same key survives death after an HTTP response or after ingestion commit.
                run_key = f"pilot:{pilot}:{s['completed_cycles']+1}"
                try:
                    result = ingest_fn(source,run_key,dsn=dsn,live=True,clock=clock)
                    if result['status'] in ('success','failed'):
                        with c.transaction():
                            c.execute('''UPDATE collection_schedule SET completed_cycles=completed_cycles+1,
                                due_at=%s,last_run_id=%s,last_status=%s WHERE pilot_id=%s AND source_id=%s''',
                                (clock()+timedelta(seconds=s['interval_seconds']),result['id'],result['status'],pilot,source))
                            c.execute('UPDATE collection_pilots SET publication_pending=true WHERE id=%s', (pilot,))
                    else:
                        # Suspended sources remain visible but never consume a fictitious cycle.
                        c.execute('UPDATE collection_schedule SET last_status=%s WHERE pilot_id=%s AND source_id=%s',
                                  (result['status'],pilot,source))
                    LOG.info('collection source=%s cycle=%s status=%s', source,s['completed_cycles']+1,result['status'])
                    beat()
                except Exception:
                    beat('source_failed:'+source)
                    LOG.error('collection_source_failed source=%s',source)
            pending = c.execute('SELECT publication_pending FROM collection_pilots WHERE id=%s', (pilot,)).fetchone()['publication_pending']
            if pending:
                # Retried after restart if either publication failed; immutable duplicates are safe.
                publish_fn('research',dsn,clock=clock)
                publish_fn('public',dsn,clock=clock)
                c.execute('UPDATE collection_pilots SET publication_pending=false WHERE id=%s', (pilot,))
            done = c.execute('SELECT bool_and(completed_cycles >= %s) AS done FROM collection_schedule WHERE pilot_id=%s', (p['cycles'],pilot)).fetchone()['done']
            state = 'complete' if done else 'expired' if clock() >= p['deadline'] else 'running'
            c.execute('UPDATE collection_pilots SET status=%s,heartbeat_at=%s,finished_at=%s WHERE id=%s',
                      (state,clock(),clock() if state != 'running' else None,pilot))
            return state
        finally:
            c.execute('SELECT pg_advisory_unlock(%s)', (key,))


def report(pilot, dsn=None):
    with connect(dsn) as c:
        p = c.execute('SELECT * FROM collection_pilots WHERE id=%s', (pilot,)).fetchone()
        rows = c.execute('''SELECT s.*,r.status AS run_status,r.failure_reason FROM collection_schedule s
            LEFT JOIN ingestion_runs r ON r.id=s.last_run_id WHERE pilot_id=%s ORDER BY source_id''', (pilot,)).fetchall()
        runs = c.execute('''SELECT r.source_id,count(DISTINCT r.id) AS cycles,
            count(a.id) AS requests,min(a.attempted_at) AS first_request,max(a.retrieved_at) AS last_retrieval,
            count(a.id) FILTER (WHERE a.http_status=200) AS http_200
            FROM ingestion_runs r LEFT JOIN ingestion_attempts a ON a.run_id=r.id
            WHERE split_part(r.idempotency_key,':',1)='pilot' AND split_part(r.idempotency_key,':',2)=%s
            GROUP BY r.source_id ORDER BY r.source_id''', (pilot,)).fetchall()
    return dict(pilot=p,schedules=rows,counts=runs)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--pilot',required=True)
    parser.add_argument('--sources',nargs='+',choices=sorted(SOURCES))
    parser.add_argument('--cycles',type=int,default=2)
    parser.add_argument('--max-seconds',type=int,default=4500)
    parser.add_argument('--status',action='store_true')
    args = parser.parse_args()
    if args.status:
        print(json.dumps(report(args.pilot),default=str)); return
    parser.error('Pilot collection is retired. Use the Railway daily job: python -m kurs.daily')
    if os.getenv('KURS_ALLOW_LIVE') != '1' or os.getenv('KURS_DELIVERY_MODE','disabled') != 'disabled':
        raise SystemExit('collector requires explicit live collection and disabled delivery')
    if not args.sources:
        parser.error('--sources explicit allowlist required')
    logging.basicConfig(level=logging.INFO,format='%(levelname)s %(message)s')
    logging.getLogger('httpx').setLevel(logging.WARNING)
    stop = threading.Event()
    for sig in (signal.SIGTERM,signal.SIGINT):
        signal.signal(sig,lambda *_: stop.set())
    timeout = int(os.getenv('KURS_SCHEMA_WAIT_SECONDS','120'))
    if not 0 <= timeout <= 600:
        raise SystemExit('invalid schema wait')
    deadline = time.monotonic()+timeout
    while not stop.is_set():
        try:
            require_schema(); break
        except SchemaNotReady:
            LOG.warning('collector_schema_not_ready')
            if time.monotonic() >= deadline:
                raise SystemExit(1) from None
            stop.wait(5)
    if stop.is_set():
        return
    initialize(args.pilot,args.sources,args.cycles,args.max_seconds)
    with connect() as c:
        persisted = c.execute('SELECT deadline FROM collection_pilots WHERE id=%s', (args.pilot,)).fetchone()['deadline']
    # A later database outage must not turn a bounded job into an idle daemon.
    wall_end = time.monotonic() + max(0, (persisted-utcnow()).total_seconds())
    while not stop.is_set():
        try:
            state = tick(args.pilot,stop=stop)
            if state in ('complete','expired'):
                print(json.dumps(report(args.pilot),default=str)); return
        except Exception:
            LOG.error('collector_tick_failed')
        remaining = wall_end-time.monotonic()
        if remaining <= 0:
            LOG.error('collector_deadline_reached')
            return
        stop.wait(min(5,remaining))
    LOG.info('collector_stopped')


if __name__ == '__main__':
    main()
