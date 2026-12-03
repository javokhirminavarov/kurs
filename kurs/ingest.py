"""Durable, idempotent ingestion; one PostgreSQL session lock per source.

A crash leaves a running run, not a partial observation batch. A subsequent
worker holding the source lock can safely resume that run. HTTP attempts commit
individually; success, observations, changes and source status commit together.
"""
import hashlib
import json
import os
import random
import time
from dataclasses import dataclass
from datetime import timedelta
from email.utils import parsedate_to_datetime

import httpx

from .adapters import ADAPTER_VERSION, SOURCES, SchemaError, parse
from .config import ROOT
from .db import connect, jb, lock_key
from .domain import digest, instant, quote, utcnow

MAX_BODY = 8_000_000


@dataclass
class Capture:
    body: bytes
    retrieved_at: object
    status: int = 200
    retry_after: str | None = None
    origin: str = "live"


def fetch(source):
    # No redirects: changed hosts/challenges require review, never a bypass.
    with httpx.Client(timeout=httpx.Timeout(15, connect=5), follow_redirects=False,
                      headers={"User-Agent": "KursXabar/1.0 (daily public rate check)", "Accept": "text/html,application/json"}) as client:
        with client.stream("GET", SOURCES[source][1]) as response:
            chunks, size = [], 0
            deadline = time.monotonic() + 25
            for chunk in response.iter_bytes():
                size += len(chunk)
                if size > MAX_BODY or time.monotonic() > deadline:
                    raise ValueError("response exceeds size/time budget")
                chunks.append(chunk)
            return Capture(b"".join(chunks), utcnow(), response.status_code, response.headers.get("Retry-After"))


def fixture_capture(source, cycle="cycle-1"):
    if cycle not in ("cycle-1", "cycle-2", "cycle-3"):
        raise ValueError("unknown captured cycle")
    folder = ROOT / "research/evidence/cycles" / cycle
    meta = json.loads((folder / f"{source}.meta.json").read_text(encoding="utf-8"))
    body = (folder / f"{source}.body").read_bytes()
    if hashlib.sha256(body).hexdigest() != meta["sha256"] or len(body) != meta["bytes"]:
        raise ValueError("captured fixture integrity failure")
    return Capture(body, instant(meta["retrieved_at"]), meta["status"], origin="fixture")


def save_body(conn, body):
    body_hash = hashlib.sha256(body).hexdigest()
    conn.execute("INSERT INTO raw_bodies(hash,body) VALUES (%s,%s) ON CONFLICT DO NOTHING", (body_hash, body))
    return body_hash


def retry_seconds(value, now):
    if value is None:
        return None
    try:
        return max(0, int(value))
    except ValueError:
        try:
            return max(0, int((parsedate_to_datetime(value) - now).total_seconds()))
        except (ValueError, TypeError, OverflowError):
            return None


def ingest(source, key, *, dsn=None, capture=None, live=False, synthetic_rows=None,
           fetcher=fetch, sleeper=time.sleep, clock=utcnow):
    if live and os.getenv("KURS_ALLOW_LIVE") != "1":
        raise ValueError("live collection requires KURS_ALLOW_LIVE=1 and --live")
    if sum((capture is not None, live, synthetic_rows is not None)) != 1:
        raise ValueError("choose exactly one explicit input mode")
    mode = "live" if live else "synthetic" if synthetic_rows is not None else "fixture"
    identity = digest({"mode": mode, "body": hashlib.sha256(capture.body).hexdigest() if capture else None,
                       "retrieved_at": capture.retrieved_at if capture else None, "rows": synthetic_rows})
    with connect(dsn) as conn:
        # Nonblocking acquisition prevents duplicate workers from making HTTP calls.
        acquired = conn.execute("SELECT pg_try_advisory_lock(%s) AS locked", (lock_key(source),)).fetchone()["locked"]
        if not acquired:
            return {"status": "busy", "source_id": source}
        try:
            src = conn.execute("SELECT s.*,p.rules FROM sources s JOIN source_policies p ON p.id=s.active_policy_id WHERE s.id=%s", (source,)).fetchone()
            if src is None:
                raise ValueError("unknown/unseeded source")
            if src["synthetic"] != (mode == "synthetic"):
                raise ValueError("synthetic and real inputs cannot be mixed")
            previous = conn.execute("SELECT * FROM ingestion_runs WHERE source_id=%s AND idempotency_key=%s", (source, key)).fetchone()
            if previous and previous["input_identity"] != identity:
                raise ValueError("idempotency key reused for different input")
            if previous and previous["status"] != "running":
                return previous
            now = clock()
            if live and (src["suspended"] or src["next_allowed_at"] and now < src["next_allowed_at"]):
                return {"status": "deferred", "source_id": source, "reason": src["failure_reason"], "next_allowed_at": src["next_allowed_at"]}
            with conn.transaction():
                # Every running run for this source is abandoned: we exclusively own its lock.
                conn.execute("""UPDATE ingestion_runs SET status='failed',failure_reason='interrupted_before_completion',finished_at=%s
                             WHERE source_id=%s AND status='running' AND idempotency_key<>%s""", (now, source, key))
                if previous:
                    run_id = previous["id"]
                    conn.execute("UPDATE ingestion_runs SET recovery_count=recovery_count+1 WHERE id=%s", (run_id,))
                else:
                    run_id = conn.execute("""INSERT INTO ingestion_runs(source_id,idempotency_key,input_identity,started_at,mode,status)
                                          VALUES (%s,%s,%s,%s,%s,'running') RETURNING id""", (source, key, identity, now, mode)).fetchone()["id"]
                conn.execute("UPDATE sources SET last_attempt=%s WHERE id=%s", (now, source))
            try:
                result = capture
                if mode == "synthetic":
                    result = Capture(json.dumps(synthetic_rows, sort_keys=True).encode(), now, origin="synthetic")
                used = conn.execute("SELECT count(*) AS n FROM ingestion_attempts WHERE run_id=%s", (run_id,)).fetchone()["n"]
                recovered = conn.execute("""SELECT a.*,b.body FROM ingestion_attempts a JOIN raw_bodies b ON b.hash=a.body_hash
                                          WHERE a.run_id=%s AND a.http_status=200 ORDER BY a.id DESC LIMIT 1""", (run_id,)).fetchone() if previous else None
                retry_delay = None
                for attempt in range(0 if recovered else used, 3):
                    if recovered:
                        # Resume parsing the committed response; don't re-fetch or double-count it.
                        result = Capture(bytes(recovered["body"]), recovered["retrieved_at"], origin=mode)
                        break
                    error = None
                    if live:
                        try:
                            result = fetcher(source)
                        except (httpx.HTTPError, ValueError, OSError) as exc:
                            result, error = None, f"{type(exc).__name__}: {exc}"
                    with conn.transaction():
                        body_hash = save_body(conn, result.body) if result else None
                        conn.execute("""INSERT INTO ingestion_attempts(run_id,attempted_at,http_status,error,body_hash,origin,retrieved_at)
                                     VALUES (%s,%s,%s,%s,%s,%s,%s)""",
                                     (run_id, clock(), result.status if result else None, error, body_hash, mode, instant(result.retrieved_at) if result else None))
                        if result and result.status == 200:
                            # Fixture time is original capture time, never import time.
                            conn.execute("UPDATE sources SET last_http_success=GREATEST(last_http_success,%s) WHERE id=%s", (instant(result.retrieved_at), source))
                    if result and result.status == 200:
                        break
                    status = result.status if result else None
                    if result and status in (401, 403):
                        conn.execute("UPDATE sources SET suspended=true WHERE id=%s", (source,))
                    retry_delay = retry_seconds(result.retry_after, clock()) if result else None
                    if retry_delay is not None and retry_delay > 10:
                        conn.execute("UPDATE sources SET next_allowed_at=%s WHERE id=%s", (clock() + timedelta(seconds=retry_delay), source))
                        raise ValueError(f"HTTP {status}; Retry-After deferred")
                    if not live or attempt == 2 or status not in (None, 429, 500, 502, 503, 504):
                        raise ValueError(error or f"HTTP {status}")
                    sleeper(max(retry_delay or 0, 2 ** attempt + random.uniform(0, 0.25)))
                else:
                    raise ValueError("attempt budget exhausted after restart")
                retrieved = instant(result.retrieved_at)
                rows = synthetic_rows if mode == "synthetic" else parse(source, result.body)
                if not rows or len({q["currency"] for q in rows}) != len(rows):
                    raise SchemaError("empty/duplicate observation batch")
                body_hash = hashlib.sha256(result.body).hexdigest()
                # Normalized prices/availability only. Timestamps/HTML/scale cannot create rate changes.
                prices = []
                for q in rows:
                    price = {k: q[k] for k in ("currency", "buy", "sell", "reference", "definition", "geography")}
                    for side in ("buy", "sell", "reference"):
                        value = price[side]
                        if value is not None and "." in value:
                            price[side] = value.rstrip("0").rstrip(".")
                    prices.append(price)
                price_hash = digest(sorted(prices, key=lambda q: q["currency"]))
                with conn.transaction():
                    latest = conn.execute("SELECT price_hash,retrieved_at FROM ingestion_runs WHERE source_id=%s AND status='success' ORDER BY retrieved_at DESC,id DESC LIMIT 1", (source,)).fetchone()
                    if latest and retrieved < latest["retrieved_at"]:
                        raise ValueError("out_of_order_capture; historical replay must use an empty database or chronological cycles")
                    for q in rows:
                        q = q | dict(source_id=source, bank_id=src["bank_id"], source_url=src["url"],
                                     retrieved_at=retrieved.isoformat(), body_hash=body_hash, adapter_version=ADAPTER_VERSION,
                                     data_kind="synthetic" if src["synthetic"] else "real_research")
                        conn.execute("""INSERT INTO observations(run_id,source_id,currency,buy,sell,reference,nominal,retrieved_at,payload)
                                     VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s)""",
                                     (run_id, source, q["currency"], q["buy"], q["sell"], q["reference"], q["effective_nominal"], retrieved, jb(q)))
                    changed = latest is None or price_hash != latest["price_hash"]
                    if changed:
                        conn.execute("INSERT INTO price_changes(source_id,run_id,observed_at,price_hash) VALUES (%s,%s,%s,%s)", (source, run_id, retrieved, price_hash))
                    conn.execute("""UPDATE ingestion_runs SET status='success',finished_at=%s,retrieved_at=%s,body_hash=%s,price_hash=%s,observation_count=%s WHERE id=%s""",
                                 (clock(), retrieved, body_hash, price_hash, len(rows), run_id))
                    conn.execute("""UPDATE sources SET last_parse_success=%s,last_rate_change=CASE WHEN %s THEN %s ELSE last_rate_change END,
                                 last_source_time=%s,failure_reason=NULL,quarantine_reasons=%s,
                                 next_allowed_at=%s WHERE id=%s""",
                                 (retrieved, changed and latest is not None, retrieved, rows[0]["source_time"],
                                  jb([{ "currency": q["currency"], "numeric_issues": q["numeric_issues"], "review_flags": q["review_flags"]}
                                      for q in rows if q["numeric_issues"] or q["review_flags"]]),
                                  clock() + timedelta(seconds=src["rules"]["poll_seconds"]) if live else None, source))
            except Exception as exc:
                reason = f"{type(exc).__name__}: {exc}"[:2000]
                with conn.transaction():
                    conn.execute("UPDATE ingestion_runs SET status='failed',finished_at=%s,failure_reason=%s WHERE id=%s", (clock(), reason, run_id))
                    conn.execute("UPDATE sources SET failure_reason=%s,suspended=suspended OR %s,next_allowed_at=GREATEST(next_allowed_at,%s) WHERE id=%s",
                                 (reason, live and isinstance(exc, SchemaError), clock() + timedelta(seconds=src["rules"]["poll_seconds"]) if live else None, source))
            return conn.execute("SELECT * FROM ingestion_runs WHERE id=%s", (run_id,)).fetchone()
        finally:
            conn.execute("SELECT pg_advisory_unlock(%s)", (lock_key(source),))


def demo(dsn=None):
    """Deliberately synthetic three-bank tie and direction demonstration."""
    from .seed import seed
    seed(dsn, synthetic=True)
    key = "demo-" + utcnow().isoformat()
    return [ingest(source, key, dsn=dsn, synthetic_rows=[quote("USD", buy=buy, sell=sell, original_nominal="1")])
            for source, buy, sell in [("synthetic-a", "12000", "12100"),
                                      ("synthetic-b", "12050", "12080"),
                                      ("synthetic-c", "12050", "12120")]]
