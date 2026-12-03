from datetime import timedelta

from .db import connect
from .domain import jsonable, utcnow


def public_policy(rules):
    return (rules.get('distribution') == 'public'
            and all(rules.get(axis + '_approved') is True for axis in ('product', 'unit', 'geography')))


def public_sources(dsn=None):
    """Intentional presentation contract; never serialize the internal status row."""
    with connect(dsn) as conn:
        rows = conn.execute('''SELECT s.id,s.bank_id,s.url,s.kind,p.rules
            FROM sources s JOIN source_policies p ON p.id=s.active_policy_id
            WHERE NOT s.synthetic AND NOT s.suspended ORDER BY s.id''').fetchall()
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


def references(dsn=None):
    with connect(dsn) as conn:
        rows = conn.execute("""SELECT o.id,o.payload FROM observations o JOIN ingestion_runs r ON r.id=o.run_id
          WHERE r.id=(SELECT id FROM ingestion_runs WHERE source_id='cbu' AND status='success' ORDER BY retrieved_at DESC,id DESC LIMIT 1)
          ORDER BY o.currency""").fetchall()
        src = conn.execute("SELECT last_parse_success FROM sources WHERE id='cbu'").fetchone()
    now = utcnow()
    return jsonable(dict(kind="reference", source="CBU", calculated_at=now,
        collection_stale=not src or not src["last_parse_success"] or src["last_parse_success"] + timedelta(hours=6) <= now,
        reference_date_note="Official effective date, not an intraday bank update; never an executable offer.",
        rates=[r["payload"] | {"observation_id": r["id"]} for r in rows]))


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
