from datetime import datetime, timedelta
from zoneinfo import ZoneInfo
import re

from .db import connect
from .domain import jsonable, utcnow


def failure_summary(reason, suspended=False):
    """Public diagnostic code only, never raw exceptions or connection details."""
    reason = reason or ''
    http = re.search(r'HTTP\s+(\d{3})', reason, re.I)
    if http:
        return 'HTTP ' + http[1]
    for code in ('ConnectTimeout', 'ReadTimeout', 'ConnectError', 'ReadError',
                 'SchemaError', 'JSONDecodeError', 'SSLError'):
        if code in reason:
            return code
    if 'challenge' in reason.lower():
        return 'access_challenge'
    return 'collection_held' if suspended else 'collection_failed'


def public_policy(rules):
    return (rules.get('distribution') == 'public'
            and all(rules.get(axis + '_approved') is True for axis in ('product', 'unit', 'geography')))


def public_sources(dsn=None):
    """Intentional presentation contract; never serialize the internal status row."""
    with connect(dsn) as conn:
        rows = conn.execute('''SELECT s.id,s.bank_id,s.url,s.kind,p.rules
            FROM sources s JOIN source_policies p ON p.id=s.active_policy_id
            WHERE NOT s.synthetic ORDER BY s.id''').fetchall()
    return dict(calculated_at=utcnow().isoformat(), sources=[
        {k: r[k] for k in ('id', 'bank_id', 'url', 'kind')}
        for r in rows if public_policy(r['rules']) or
        (r['id'] == 'cbu' and r['kind'] == 'reference' and r['rules'].get('distribution') == 'reference_only')])


def sources_status(dsn=None):
    with connect(dsn) as conn:
        rows = conn.execute("""SELECT s.*,p.version AS policy_version,p.decision_reason,p.rules,
             (SELECT count(*) FROM ingestion_runs r WHERE r.source_id=s.id) AS checks,
             (SELECT count(*) FROM ingestion_runs r WHERE r.source_id=s.id AND r.status='failed') AS failed_checks,
             (SELECT count(*) FROM price_changes c WHERE c.source_id=s.id) AS observed_price_states
             FROM sources s JOIN source_policies p ON p.id=s.active_policy_id ORDER BY s.id""").fetchall()
    now = utcnow()
    for r in rows:
        r["collection_stale"] = r["last_parse_success"] is None or r["last_parse_success"] + timedelta(seconds=r["rules"]["ttl_seconds"]) <= now
    return jsonable(dict(calculated_at=now, sources=rows))


def pilot_report(dsn=None):
    with connect(dsn) as conn:
        rows = conn.execute("""SELECT source_id,mode,min(started_at) AS first_attempt,max(finished_at) AS last_completion,
          count(*) AS logical_runs,count(*) FILTER (WHERE status='success') AS success,
          count(*) FILTER (WHERE status='failed') AS failed,count(*) FILTER (WHERE status='running') AS incomplete,
          sum(recovery_count) AS recovered_runs FROM ingestion_runs GROUP BY source_id,mode ORDER BY source_id,mode""").fetchall()
        changes = conn.execute("SELECT source_id,count(*) AS observed_price_states FROM price_changes GROUP BY source_id ORDER BY source_id").fetchall()
    return jsonable(dict(report_at=utcnow(), observations=rows, changes=changes,
                         reliability_claim="Observed window only; fixture replays do not measure live reliability. First price state is a baseline, not a detected change."))


def references(dsn=None, *, clock=utcnow):
    with connect(dsn) as conn:
        rows = conn.execute("""SELECT o.id,o.payload,i.expires_at,s.failure_reason FROM latest_snapshots l
          JOIN snapshot_items i ON i.snapshot_id=l.snapshot_id
          JOIN observations o ON o.id=i.observation_id
          JOIN sources s ON s.id=o.source_id JOIN source_policies p ON p.id=s.active_policy_id
          WHERE l.mode='public' AND s.id='cbu' AND NOT s.suspended
          AND p.rules->>'distribution'='reference_only'
          ORDER BY o.currency""").fetchall()
    now = clock()
    valid = []
    for r in rows:
        q = r['payload']
        try:
            effective = datetime.strptime(q['source_time'], '%d.%m.%Y').date()
            retrieved = datetime.fromisoformat(q['retrieved_at'])
        except (ValueError, TypeError):
            continue
        if (q['kind'] != 'reference' or not q['numeric_valid'] or not q['reference']
                or retrieved > now or effective > now.astimezone(ZoneInfo('Asia/Tashkent')).date()):
            continue
        valid.append(q | {'observation_id':r['id'], 'expires_at':r['expires_at'].isoformat()})
    return jsonable(dict(kind="reference", source="CBU", calculated_at=now,
        collection_stale=not valid or any(datetime.fromisoformat(q['expires_at']) <= now for q in valid) or any(r['failure_reason'] for r in rows),
        reference_date_note="Official effective date, not an intraday bank update; never an executable offer.",
        rates=valid))


def source_history(source, dsn=None):
    with connect(dsn) as conn:
        rows = conn.execute("""SELECT c.*,row_number() OVER (ORDER BY c.observed_at,c.id)=1 AS baseline,
                               (SELECT jsonb_agg(o.payload ORDER BY o.currency) FROM observations o WHERE o.run_id=c.run_id) AS quotes
                               FROM price_changes c WHERE source_id=%s ORDER BY observed_at,id""", (source,)).fetchall()
    return jsonable(dict(source_id=source, history=rows, note="First state is a baseline; unchanged successful checks appear in runs, not here."))


def source_runs(source, dsn=None, limit=100):
    with connect(dsn) as conn:
        rows = conn.execute("""SELECT r.*,(SELECT jsonb_agg(to_jsonb(a) ORDER BY a.id) FROM ingestion_attempts a WHERE a.run_id=r.id) AS attempts
                             FROM ingestion_runs r WHERE source_id=%s ORDER BY started_at DESC,id DESC LIMIT %s""", (source, limit)).fetchall()
    return jsonable(dict(source_id=source, runs=rows))
