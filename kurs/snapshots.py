import uuid
from datetime import timedelta

from .db import connect, jb
from .domain import POLICY_VERSION, calculate, exclusion_reasons, jsonable, utcnow


def publish(mode="public", dsn=None, *, clock=utcnow, before_commit=None):
    if mode not in ("public", "research", "synthetic"):
        raise ValueError("unknown snapshot mode")
    with connect(dsn) as conn, conn.transaction():
        # Serialize publishers. A single statement-level MVCC view below selects
        # policies and complete success runs together; no per-source read skew.
        conn.execute("SELECT pg_advisory_xact_lock(700003)")
        rows = conn.execute("""
            SELECT s.id,s.kind,s.bank_id,p.id AS policy_id,p.version,p.rules,
                   o.id AS observation_id,o.payload,o.retrieved_at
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
            q = row["payload"] | {"expires_at": expiry.isoformat()}
            frozen = {side: exclusion_reasons(q, row["rules"], now=now, side=side, mode=mode) for side in ("buy", "sell")}
            conn.execute("INSERT INTO snapshot_items(snapshot_id,source_id,observation_id,expires_at,frozen_reasons) VALUES (%s,%s,%s,%s,%s)",
                         (snapshot_id, row["id"], row["observation_id"], expiry, jb(frozen)))
        conn.execute("INSERT INTO snapshot_publications(snapshot_id) VALUES (%s)", (snapshot_id,))
        conn.execute("INSERT INTO latest_snapshots(mode,snapshot_id) VALUES (%s,%s) ON CONFLICT(mode) DO UPDATE SET snapshot_id=EXCLUDED.snapshot_id", (mode, snapshot_id))
        if before_commit:
            before_commit(snapshot_id)
        return str(snapshot_id)


def read_snapshot(mode="public", snapshot_id=None, dsn=None):
    with connect(dsn) as conn:
        if snapshot_id:
            snapshot = conn.execute("SELECT s.* FROM snapshots s JOIN snapshot_publications p ON p.snapshot_id=s.id WHERE s.id=%s AND s.mode=%s", (uuid.UUID(str(snapshot_id)), mode)).fetchone()
        else:
            snapshot = conn.execute("SELECT s.* FROM latest_snapshots l JOIN snapshots s ON s.id=l.snapshot_id WHERE l.mode=%s", (mode,)).fetchone()
        if snapshot is None:
            raise LookupError("no snapshot for this mode")
        rows = conn.execute("""SELECT o.id,o.payload,i.expires_at,i.frozen_reasons FROM snapshot_items i
                             JOIN observations o ON o.id=i.observation_id WHERE snapshot_id=%s ORDER BY o.source_id,o.currency""", (snapshot["id"],)).fetchall()
    snapshot["id"] = str(snapshot["id"])
    snapshot["observations"] = [r["payload"] | dict(id=r["id"], expires_at=r["expires_at"].isoformat(), frozen_reasons=r["frozen_reasons"]) for r in rows]
    return jsonable(snapshot)


def compare(currency, direction, amount, *, mode="public", snapshot_id=None, dsn=None, now=None):
    snapshot = read_snapshot(mode, snapshot_id, dsn)
    # CBU reference-only currencies are not supported commercial comparison inputs.
    supported = {q["currency"] for q in snapshot["observations"] if q["kind"] == "commercial"}
    if currency not in supported:
        raise ValueError("unsupported comparison currency")
    result = calculate(snapshot["observations"], snapshot["source_policies"], snapshot_id=snapshot["id"],
                       now=now or utcnow(), currency=currency, direction=direction, amount=amount, mode=mode)
    result["policy_version"] = snapshot["policy_version"]
    result["snapshot_created_at"] = snapshot["created_at"]
    # Presentation enrichment only; eligibility and all monetary values remain
    # determined by the frozen snapshot and decimal calculation above.
    with connect(dsn) as conn:
        names = {r["id"]: r["name"] for r in conn.execute("SELECT id,name FROM banks").fetchall()}
        failed = conn.execute("SELECT id FROM sources WHERE synthetic=%s AND failure_reason IS NOT NULL ORDER BY id", (mode == "synthetic",)).fetchall()
    result["source_health"] = {"failed_sources": [r["id"] for r in failed]}
    for offer in result["offers"]:
        offer["bank_name"] = names[offer["bank_id"]]
    for excluded in result["coverage"]["excluded"]:
        observation = next((q for q in snapshot["observations"] if q["source_id"] == excluded["source_id"]), None)
        if observation:
            excluded["bank_id"] = observation["bank_id"]
            excluded["bank_name"] = names.get(observation["bank_id"], observation["bank_id"])
        quote = next((q for q in snapshot["observations"] if q["id"] == excluded.get("observation_id")), None)
        if quote:
            excluded["source"] = {key: quote[key] for key in
                                  ("source_time", "source_time_precision", "source_timezone", "source_url", "expires_at")}
            excluded["source"]["checked_at"] = quote["retrieved_at"]
    return result


def snapshot_view(mode="public", snapshot_id=None, dsn=None, now=None):
    snapshot = read_snapshot(mode, snapshot_id, dsn)
    now = now or utcnow()
    for q in snapshot["observations"]:
        p = snapshot["source_policies"][q["source_id"]]
        q["current_exclusions"] = {side: exclusion_reasons(q, p, now=now, side=side, mode=mode) for side in ("buy", "sell")}
    snapshot["calculated_at"] = now.isoformat()
    snapshot["data_kind"] = "synthetic" if mode == "synthetic" else "real_research"
    return snapshot


def coverage(mode="public", dsn=None):
    snapshot = read_snapshot(mode, dsn=dsn)
    now = utcnow()
    currencies = sorted({q["currency"] for q in snapshot["observations"] if q["kind"] == "commercial"})
    return dict(snapshot_id=snapshot["id"], calculated_at=now.isoformat(), currencies=[
        dict(currency=currency, **{direction: calculate(snapshot["observations"], snapshot["source_policies"],
            snapshot_id=snapshot["id"], now=now, currency=currency, direction=direction, amount="1", mode=mode)["coverage"]
            for direction in ("Sotaman", "Sotib olaman")}) for currency in currencies])
