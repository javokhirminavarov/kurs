import uuid
from datetime import timedelta

from .db import connect, jb
from .domain import POLICY_VERSION, calculate, exclusion_reasons, jsonable, utcnow
from .status import public_policy, public_sources


def publish(mode="public", dsn=None, *, clock=utcnow, before_commit=None):
    if mode not in ("public", "research", "synthetic"):
        raise ValueError("unknown snapshot mode")
    with connect(dsn) as conn, conn.transaction():
        # Serialize publishers. A single statement-level MVCC view below selects
        # policies and complete success runs together; no per-source read skew.
        conn.execute("SELECT pg_advisory_xact_lock(700003)")
        rows = conn.execute("""
            SELECT s.id,s.kind,s.bank_id,p.id AS policy_id,p.version,p.rules,
                   o.id AS observation_id,o.payload,o.retrieved_at,s.failure_reason,s.suspended
            FROM sources s JOIN source_policies p ON p.id=s.active_policy_id
            LEFT JOIN LATERAL (SELECT id FROM ingestion_runs WHERE source_id=s.id AND status='success'
                               ORDER BY retrieved_at DESC,id DESC LIMIT 1) r ON true
            LEFT JOIN observations o ON o.run_id=r.id
            WHERE s.synthetic=%s ORDER BY s.id,o.currency
        """, (mode == "synthetic",)).fetchall()
        policies = {r["id"]: r["rules"] | {"policy_id": r["policy_id"], "version": r["version"]} for r in rows}
        snapshot_id, now = uuid.uuid4(), clock()
        conn.execute("INSERT INTO snapshots(id,mode,created_at,policy_version,source_policies) VALUES (%s,%s,%s,%s,%s)",
                     (snapshot_id, mode, now, POLICY_VERSION, jb(policies)))
        for row in rows:
            if row["observation_id"] is None:
                continue
            expiry = row["retrieved_at"] + timedelta(seconds=row["rules"]["ttl_seconds"])
            if row['rules'].get('freshness_schedule'):
                from .daily import next_check
                expiry = next_check(row['retrieved_at']) + timedelta(minutes=30)
            q = row["payload"] | {"expires_at": expiry.isoformat(),
                                  'collection_failed': bool(row['failure_reason'] or row['suspended'])}
            frozen = {side: exclusion_reasons(q, row["rules"], now=now, side=side, mode=mode) for side in ("buy", "sell")}
            conn.execute("INSERT INTO snapshot_items(snapshot_id,source_id,observation_id,expires_at,frozen_reasons) VALUES (%s,%s,%s,%s,%s)",
                         (snapshot_id, row["id"], row["observation_id"], expiry, jb(frozen)))
        conn.execute("INSERT INTO snapshot_publications(snapshot_id) VALUES (%s)", (snapshot_id,))
        conn.execute("INSERT INTO latest_snapshots(mode,snapshot_id) VALUES (%s,%s) ON CONFLICT(mode) DO UPDATE SET snapshot_id=EXCLUDED.snapshot_id", (mode, snapshot_id))
        if before_commit:
            before_commit(snapshot_id)
        return str(snapshot_id)


def read_snapshot(mode="public", snapshot_id=None, dsn=None, *, public_only=False):
    if public_only and mode != "public":
        raise ValueError("Only public mode is available")
    with connect(dsn) as conn:
        if snapshot_id:
            snapshot = conn.execute("SELECT s.* FROM snapshots s JOIN snapshot_publications p ON p.snapshot_id=s.id WHERE s.id=%s AND s.mode=%s", (uuid.UUID(str(snapshot_id)), mode)).fetchone()
        else:
            snapshot = conn.execute("SELECT s.* FROM latest_snapshots l JOIN snapshots s ON s.id=l.snapshot_id WHERE l.mode=%s", (mode,)).fetchone()
        if snapshot is None:
            raise LookupError("no snapshot for this mode")
        rows = conn.execute("""SELECT o.id,o.payload,i.expires_at,i.frozen_reasons FROM snapshot_items i
                             JOIN observations o ON o.id=i.observation_id WHERE snapshot_id=%s ORDER BY o.source_id,o.currency""", (snapshot["id"],)).fetchall()
        failed = {r['id'] for r in conn.execute('SELECT id FROM sources WHERE failure_reason IS NOT NULL OR suspended').fetchall()}
    snapshot["id"] = str(snapshot["id"])
    snapshot["observations"] = [r["payload"] | dict(id=r["id"], expires_at=r["expires_at"].isoformat(), frozen_reasons=r["frozen_reasons"]) for r in rows]
    for q in snapshot['observations']:
        q['collection_failed'] = q['source_id'] in failed
    if public_only:
        current = {s['id'] for s in public_sources(dsn)['sources'] if s['kind'] == 'commercial'}
        # Both frozen approval and current approval are required. Revocation
        # cannot be bypassed by requesting an older public snapshot ID.
        snapshot['source_policies'] = {sid: p for sid, p in snapshot['source_policies'].items()
                                       if sid in current and public_policy(p)}
        snapshot['observations'] = [q for q in snapshot['observations']
                                    if q['source_id'] in snapshot['source_policies']]
    return jsonable(snapshot)


def compare(currency, direction, amount, *, mode="public", snapshot_id=None, dsn=None, now=None, public_only=False):
    now = now or utcnow()
    snapshot = read_snapshot(mode, snapshot_id, dsn, public_only=public_only)
    # CBU reference-only currencies are not supported commercial comparison inputs.
    supported = {q["currency"] for q in snapshot["observations"] if q["kind"] == "commercial"}
    if currency not in supported and not (public_only and currency in ('USD', 'EUR', 'RUB', 'GBP', 'CHF', 'JPY', 'KZT', 'CNY')):
        raise ValueError("unsupported comparison currency")
    result = calculate(snapshot["observations"], snapshot["source_policies"], snapshot_id=snapshot["id"],
                       now=now, currency=currency, direction=direction, amount=amount, mode=mode)
    result["policy_version"] = snapshot["policy_version"]
    result["snapshot_created_at"] = snapshot["created_at"]
    from .daily import next_check
    result['daily_schedule'] = {'time': '09:00', 'timezone': 'Asia/Tashkent',
                               'checked_at': snapshot['created_at'],
                               'next_check': next_check(now).isoformat()}
    # Presentation enrichment only; eligibility and all monetary values remain
    # determined by the frozen snapshot and decimal calculation above.
    with connect(dsn) as conn:
        from .rate_changes import load_history, enrich_changes
        history = load_history(conn, snapshot, currency, now)
        names = {r["id"]: r["name"] for r in conn.execute("SELECT id,name FROM banks").fetchall()}
        failed = conn.execute("SELECT id,failure_reason,suspended,last_attempt,last_parse_success FROM sources WHERE synthetic=%s AND (failure_reason IS NOT NULL OR suspended) ORDER BY id", (mode == "synthetic",)).fetchall()
    result["source_health"] = {"failed_sources": [r["id"] for r in failed if not public_only or r['id'] in snapshot['source_policies']]}
    if result['source_health']['failed_sources']:
        from .status import failure_summary
        result['source_health']['failure_details'] = [dict(source_id=r['id'],
            reason=failure_summary(r['failure_reason'], r['suspended']),
            attempted_at=jsonable(r['last_attempt']), last_success_at=jsonable(r['last_parse_success']))
            for r in failed if r['id'] in result['source_health']['failed_sources']]
    for offer in result["offers"]:
        offer["bank_name"] = names[offer["bank_id"]]
    for excluded in result["coverage"]["excluded"]:
        observation = next((q for q in snapshot["observations"] if q["source_id"] == excluded["source_id"]), None)
        from .bank_adapters import CATALOG
        bank = CATALOG.get(excluded['source_id'])
        if bank:
            excluded.update(bank_id=bank['bank_id'], bank_name=bank['name'])
        if observation:
            excluded["bank_id"] = observation["bank_id"]
            excluded["bank_name"] = names.get(observation["bank_id"], observation["bank_id"])
        quote = next((q for q in snapshot["observations"] if q["id"] == excluded.get("observation_id")), None)
        if quote:
            excluded['retained_rate'] = quote['buy' if direction == 'Sotaman' else 'sell']
            excluded["source"] = {key: quote[key] for key in
                                  ("source_time", "source_time_precision", "source_timezone", "source_url", "expires_at")}
            excluded["source"]["checked_at"] = quote["retrieved_at"]
            excluded['source']['conditions'] = quote.get('source_metadata', {}).get('conditions')
    enrich_changes(result, snapshot, history, now)
    return result


def snapshot_view(mode="public", snapshot_id=None, dsn=None, now=None, *, public_only=False):
    snapshot = read_snapshot(mode, snapshot_id, dsn, public_only=public_only)
    now = now or utcnow()
    for q in snapshot["observations"]:
        p = snapshot["source_policies"][q["source_id"]]
        q["current_exclusions"] = {side: exclusion_reasons(q, p, now=now, side=side, mode=mode) for side in ("buy", "sell")}
    snapshot["calculated_at"] = now.isoformat()
    snapshot["data_kind"] = "synthetic" if mode == "synthetic" else "real_research"
    if public_only:
        snapshot.pop('source_policies')
        snapshot['data_kind'] = 'public'
        fields = ('id', 'source_id', 'bank_id', 'currency', 'kind', 'buy', 'sell',
                  'retrieved_at', 'expires_at', 'source_url', 'source_time',
                  'source_time_precision', 'source_timezone', 'current_exclusions')
        snapshot['observations'] = [{k: q[k] for k in fields} for q in snapshot['observations']]
    return snapshot


def coverage(mode="public", dsn=None, *, public_only=False):
    snapshot = read_snapshot(mode, dsn=dsn, public_only=public_only)
    now = utcnow()
    currencies = sorted({q["currency"] for q in snapshot["observations"] if q["kind"] == "commercial"})
    return dict(snapshot_id=snapshot["id"], calculated_at=now.isoformat(), currencies=[
        dict(currency=currency, **{direction: calculate(snapshot["observations"], snapshot["source_policies"],
            snapshot_id=snapshot["id"], now=now, currency=currency, direction=direction, amount="1", mode=mode)["coverage"]
            for direction in ("Sotaman", "Sotib olaman")}) for currency in currencies])
