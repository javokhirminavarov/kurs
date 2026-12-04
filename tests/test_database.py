import json
import threading
from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta
from decimal import Decimal

import httpx
import psycopg
import pytest

from kurs.branches import import_branches, list_branches
from kurs.db import connect, jb, lock_key, migrate
from kurs.domain import quote
from kurs.ingest import Capture, fixture_capture, ingest
from kurs.seed import policy
from kurs.snapshots import compare, publish, read_snapshot, snapshot_view
from kurs.status import pilot_report, sources_status
from test_domain import NOW


def run(dsn, source="synthetic-a", key="one", at=NOW, **changes):
    return ingest(source, key, dsn=dsn, clock=lambda: at,
                  synthetic_rows=[quote("USD", **({"buy": "12000", "sell": "12100"} | changes))])


def counts(dsn):
    with connect(dsn) as conn:
        return {table: conn.execute(f"SELECT count(*) AS n FROM {table}").fetchone()["n"]
                for table in ("observations", "ingestion_runs", "price_changes", "ingestion_attempts", "snapshots")}


def test_real_postgres_migrations_idempotent(dsn):
    migrate(dsn)
    with connect(dsn) as conn:
        assert int(conn.execute("SHOW server_version_num").fetchone()['server_version_num']) // 10000 in (17, 18)
        assert conn.execute("SELECT count(*) AS n FROM schema_migrations").fetchone()["n"] == 11
        assert conn.execute("SELECT count(*) AS n FROM banks WHERE NOT synthetic").fetchone()["n"] == 35


def test_unchanged_checks_changes_and_idempotence(dsn):
    first = run(dsn)
    assert first["status"] == "success"
    assert run(dsn)["id"] == first["id"]
    second = run(dsn, key="two", at=NOW + timedelta(minutes=1))
    assert second["status"] == "success"
    assert counts(dsn) == dict(observations=2, ingestion_runs=2, price_changes=1, ingestion_attempts=2, snapshots=0)
    run(dsn, key="three", at=NOW + timedelta(minutes=2), buy="12001")
    assert counts(dsn)["price_changes"] == 2
    with connect(dsn) as conn:
        source = conn.execute("SELECT * FROM sources WHERE id='synthetic-a'").fetchone()
        assert source["last_rate_change"] == NOW + timedelta(minutes=2)
        assert conn.execute("SELECT buy FROM observations ORDER BY id LIMIT 1").fetchone()["buy"] == Decimal("12000")
    with pytest.raises(ValueError, match="idempotency"):
        run(dsn, buy="12002")


def test_all_research_cycles_unchanged_and_public_excluded(dsn):
    for cycle in ("cycle-1", "cycle-2", "cycle-3"):
        for source in ("kapitalbank", "infinbank", "ofb", "cbu"):
            assert ingest(source, cycle, dsn=dsn, capture=fixture_capture(source, cycle))["status"] == "success"
    assert counts(dsn)["observations"] == 282
    assert counts(dsn)["price_changes"] == 4
    pub = publish("public", dsn, clock=lambda: NOW)
    research = publish("research", dsn, clock=lambda: NOW)
    for mode, sid in [("public", pub), ("research", research)]:
        result = compare("USD", "Sotaman", "100", mode=mode, snapshot_id=sid, dsn=dsn, now=NOW)
        assert not result["offers"]
        assert all('distribution_ineligible' in e['reasons'] or 'currency_unavailable' in e['reasons'] for e in result['coverage']['excluded'])
    assert len(read_snapshot("research", dsn=dsn)["observations"]) == 94
    assert len(pilot_report(dsn)["observations"]) == 4


def test_snapshot_expiry_policy_freeze_and_immutability(dsn):
    run(dsn)
    sid = publish("synthetic", dsn, clock=lambda: NOW)
    assert compare("USD", "Sotaman", "100.25", mode="synthetic", dsn=dsn, now=NOW)["offers"]
    assert not compare("USD", "Sotaman", "100.25", mode="synthetic", snapshot_id=sid, dsn=dsn, now=NOW+timedelta(minutes=15))["offers"]
    with connect(dsn) as conn:
        new_id = conn.execute("INSERT INTO source_policies(source_id,version,decision_reason,rules) VALUES ('synthetic-a','v2','test hold',%s) RETURNING id",
                              (jb(policy("synthetic-a", True) | {"distribution": "research_only"}),)).fetchone()["id"]
        conn.execute("UPDATE sources SET active_policy_id=%s WHERE id='synthetic-a'", (new_id,))
        for table in ("observations", "source_policies", "snapshot_items", "snapshots"):
            with pytest.raises(psycopg.errors.RaiseException):
                conn.execute(f"DELETE FROM {table}")
        with pytest.raises(psycopg.errors.RaiseException, match="sealed"):
            conn.execute("INSERT INTO snapshot_items SELECT * FROM snapshot_items WHERE snapshot_id=%s", (sid,))
    assert compare("USD", "Sotaman", "1", mode="synthetic", snapshot_id=sid, dsn=dsn, now=NOW)["offers"]
    newer = publish("synthetic", dsn, clock=lambda: NOW)
    assert not compare("USD", "Sotaman", "1", mode="synthetic", snapshot_id=newer, dsn=dsn, now=NOW)["offers"]


def test_atomic_publication_rollback_and_readers(dsn):
    run(dsn)
    old = publish("synthetic", dsn, clock=lambda: NOW)
    entered, release = threading.Event(), threading.Event()

    def pause(_sid):
        entered.set()
        assert release.wait(10)

    with ThreadPoolExecutor() as pool:
        future = pool.submit(publish, "synthetic", dsn, clock=lambda: NOW, before_commit=pause)
        assert entered.wait(10)
        assert read_snapshot("synthetic", dsn=dsn)["id"] == old
        release.set()
        new = future.result()
    assert read_snapshot("synthetic", dsn=dsn)["id"] == new

    def fail(_sid):
        raise RuntimeError("simulate publisher crash")

    with pytest.raises(RuntimeError):
        publish("synthetic", dsn, before_commit=fail)
    assert read_snapshot("synthetic", dsn=dsn)["id"] == new
    assert counts(dsn)["snapshots"] == 2


def test_concurrent_ingestion_source_lock_and_retry(dsn):
    with connect(dsn) as conn:
        conn.execute("SELECT pg_advisory_lock(%s)", (lock_key("synthetic-a"),))
        assert run(dsn)["status"] == "busy"
    with ThreadPoolExecutor(max_workers=4) as pool:
        results = list(pool.map(lambda _: run(dsn), range(4)))
    assert all(r["status"] in ("success", "busy") for r in results)
    assert run(dsn)["status"] == "success"
    assert counts(dsn)["ingestion_runs"] == 1
    assert counts(dsn)["observations"] == 1


def test_interrupted_run_recovery(dsn, monkeypatch):
    monkeypatch.setenv("KURS_ALLOW_LIVE", "1")

    class Crash(BaseException):
        pass

    def crash(_source):
        raise Crash()

    with pytest.raises(Crash):
        ingest("ofb", "interrupted", dsn=dsn, live=True, fetcher=crash, clock=lambda: NOW)
    with connect(dsn) as conn:
        assert conn.execute("SELECT status FROM ingestion_runs").fetchone()["status"] == "running"
    result = ingest("ofb", "interrupted", dsn=dsn, live=True, fetcher=lambda _: fixture_capture("ofb"), clock=lambda: NOW)
    assert result["status"] == "success"
    assert result["recovery_count"] == 1
    assert counts(dsn)["ingestion_runs"] == 1
    assert counts(dsn)["observations"] == 6


def test_bounded_retries_attempts_and_no_duplicate_results(dsn, monkeypatch):
    monkeypatch.setenv("KURS_ALLOW_LIVE", "1")
    attempts, sleeps = [], []

    def flaky(_source):
        attempts.append(1)
        if len(attempts) < 3:
            raise httpx.ConnectTimeout("synthetic timeout")
        return fixture_capture("ofb")

    kwargs = dict(dsn=dsn, live=True, fetcher=flaky, sleeper=sleeps.append, clock=lambda: NOW)
    result = ingest("ofb", "retry", **kwargs)
    assert result["status"] == "success"
    assert len(attempts) == 3 and len(sleeps) == 2
    assert counts(dsn)["ingestion_attempts"] == 3
    assert ingest("ofb", "retry", **kwargs)["id"] == result["id"]
    assert len(attempts) == 3
    assert ingest("ofb", "new", **kwargs)["status"] == "deferred"


def test_retry_after_and_auth_suspend(dsn, monkeypatch):
    monkeypatch.setenv("KURS_ALLOW_LIVE", "1")
    result = ingest("ofb", "limited", dsn=dsn, live=True, clock=lambda: NOW,
                    fetcher=lambda _: Capture(b"busy", NOW, 429, "120"), sleeper=lambda _: pytest.fail("must defer"))
    assert result["status"] == "failed"
    assert counts(dsn)["ingestion_attempts"] == 1
    result = ingest("infinbank", "auth", dsn=dsn, live=True, clock=lambda: NOW,
                    fetcher=lambda _: Capture(b"denied", NOW, 403))
    assert result["status"] == "failed"
    with connect(dsn) as conn:
        assert conn.execute("SELECT suspended FROM sources WHERE id='infinbank'").fetchone()["suspended"]


def test_partial_failure_keeps_history_without_extending_expiry(dsn):
    original = fixture_capture("ofb")
    ingest("ofb", "good", dsn=dsn, capture=original)
    ingest("infinbank", "good", dsn=dsn, capture=fixture_capture("infinbank"))
    first = publish("research", dsn)
    result = ingest("ofb", "bad", dsn=dsn, capture=Capture(b"", NOW, origin="fixture"))
    assert result["status"] == "failed"
    second = publish("research", dsn)
    before, after = read_snapshot("research", first, dsn), read_snapshot("research", second, dsn)
    # Quotes, retrieval times and expiry remain unchanged; the new publication
    # freezes the collection failure as an additional ranking exclusion.
    assert [{k: v for k, v in q.items() if k != 'frozen_reasons'} for q in before['observations']] == [
        {k: v for k, v in q.items() if k != 'frozen_reasons'} for q in after['observations']]
    assert all('collection_failed' in q['frozen_reasons']['buy']
               for q in after['observations'] if q['source_id'] == 'ofb')
    status = next(s for s in sources_status(dsn)["sources"] if s["id"] == "ofb")
    assert status["last_http_success"] == NOW.isoformat()
    assert status["last_parse_success"] == original.retrieved_at.isoformat()
    assert "empty response" in status["failure_reason"]
    assert counts(dsn)["observations"] == 12


def test_invalid_latest_side_does_not_resurrect_old_offer(dsn):
    run(dsn)
    run(dsn, key="missing", at=NOW+timedelta(seconds=1), buy=None)
    publish("synthetic", dsn, clock=lambda: NOW+timedelta(seconds=2))
    kwargs = dict(mode="synthetic", dsn=dsn, now=NOW+timedelta(seconds=2))
    assert not compare("USD", "Sotaman", "1", **kwargs)["offers"]
    assert compare("USD", "Sotib olaman", "1", **kwargs)["offers"]


def test_snapshot_unchanged_after_new_ingestion(dsn):
    run(dsn)
    old = publish("synthetic", dsn, clock=lambda: NOW)
    run(dsn, key="new", buy="12050", at=NOW+timedelta(seconds=1))
    new = publish("synthetic", dsn, clock=lambda: NOW+timedelta(seconds=2))
    assert read_snapshot("synthetic", old, dsn)["observations"][0]["buy"] == "12000"
    assert read_snapshot("synthetic", new, dsn)["observations"][0]["buy"] == "12050"


def test_branches_provenance_unknowns_and_idempotence(dsn):
    assert import_branches(dsn) == 88
    assert import_branches(dsn) == 88
    kapital = list_branches(dsn, city="Toshkent", bank="cbu-69")
    assert len(kapital) == 28
    assert len(list_branches(dsn, city="Ташкент", bank="cbu-69")) == 28
    assert all(q["location_review_status"] == "candidate_pending_review" for q in kapital)
    assert all(q["provenance"]["body_hash"] for q in kapital)
    assert all(q["holiday_exceptions"] is q["opening_status"] is q["stock"] is q["verified_branch_quote"] is None for q in kapital)
    infin = list_branches(dsn, bank="cbu-75")
    assert len(infin) == 34 and all(q["published_coordinates"]["latitude"] is None for q in infin)
    assert all(q["source_branch_id"] is None and "derived" in q["identity_basis"] for q in infin)
    ofb = list_branches(dsn, bank="cbu-81")
    assert len(ofb) == 26 and any("category_name_conflict" in q["review_flags"] for q in ofb)
    assert all(q["fx_service_evidence"]["published"] is None for q in ofb)
    with connect(dsn) as conn:
        assert conn.execute("SELECT count(*) AS n FROM branch_revisions").fetchone()["n"] == 88


def test_numeric_format_changes_are_not_price_changes(dsn):
    run(dsn, buy="12000.00", sell="12100.00")
    run(dsn, key="format-only", at=NOW + timedelta(seconds=1), buy="12000.0", sell="12100")
    assert counts(dsn)["observations"] == 2
    assert counts(dsn)["price_changes"] == 1
    with connect(dsn) as conn:
        assert conn.execute("SELECT last_rate_change FROM sources WHERE id='synthetic-a'").fetchone()["last_rate_change"] is None


def test_recovery_reuses_committed_response_without_network(dsn, monkeypatch):
    import importlib
    module = importlib.import_module("kurs.ingest")
    monkeypatch.setenv("KURS_ALLOW_LIVE", "1")
    original = module.parse

    class Crash(BaseException):
        pass

    def crash(*_args):
        raise Crash()

    monkeypatch.setattr(module, "parse", crash)
    with pytest.raises(Crash):
        ingest("ofb", "after-http", dsn=dsn, live=True, fetcher=lambda _: fixture_capture("ofb"), clock=lambda: NOW)
    assert counts(dsn)["ingestion_attempts"] == 1
    assert counts(dsn)["observations"] == 0
    monkeypatch.setattr(module, "parse", original)
    result = ingest("ofb", "after-http", dsn=dsn, live=True, fetcher=lambda _: pytest.fail("must reuse saved body"), clock=lambda: NOW)
    assert result["status"] == "success"
    assert counts(dsn)["ingestion_attempts"] == 1
    assert counts(dsn)["observations"] == 6


def test_schema_change_suspends_and_retry_budget_is_bounded(dsn, monkeypatch):
    monkeypatch.setenv("KURS_ALLOW_LIVE", "1")
    failure = ingest("ofb", "schema", dsn=dsn, live=True, clock=lambda: NOW, fetcher=lambda _: Capture(b"{}", NOW))
    assert failure["status"] == "failed"
    assert ingest("ofb", "new", dsn=dsn, live=True, clock=lambda: NOW+timedelta(days=1), fetcher=lambda _: pytest.fail("suspended"))["status"] == "deferred"
    sleeps = []
    failed = ingest("infinbank", "down", dsn=dsn, live=True, clock=lambda: NOW,
                    fetcher=lambda _: Capture(b"failure", NOW, 503), sleeper=sleeps.append)
    assert failed["status"] == "failed"
    assert len(sleeps) == 2
    assert counts(dsn)["ingestion_attempts"] == 4


def test_nonunit_nominal_future_effective_and_unavailable_currency(dsn):
    run(dsn, nominal="10", original_nominal="10", buy="123.45", sell="124.50")
    run(dsn, source="synthetic-b", effective_at=(NOW+timedelta(days=1)).isoformat())
    publish("synthetic", dsn, clock=lambda: NOW)
    result = compare("USD", "Sotaman", "100.25", mode="synthetic", dsn=dsn, now=NOW)
    assert result["best_bank_ids"] == ["synthetic-a"]
    assert Decimal(result["offers"][0]["total_uzs"]) == Decimal("1237.58625")
    assert any("future_effective" in e["reasons"] for e in result["coverage"]["excluded"])
    with pytest.raises(ValueError, match="unsupported"):
        compare("VND", "Sotaman", "1", mode="synthetic", dsn=dsn, now=NOW)
    with connect(dsn) as conn:
        assert conn.execute("SELECT nominal FROM observations WHERE source_id='synthetic-a'").fetchone()["nominal"] == Decimal("10")


def test_failed_database_write_has_no_partial_observations(dsn):
    # A malformed batch is a storage failure, not a partially visible success.
    rows = [quote("USD", buy="12000", sell="12100"), quote("EUR", buy="100", sell="101")]
    rows[1]["buy"] = "-1"
    result = ingest("synthetic-a", "invalid-db-write", dsn=dsn, synthetic_rows=rows, clock=lambda: NOW)
    assert result["status"] == "failed"
    assert counts(dsn)["observations"] == 0
    assert counts(dsn)["price_changes"] == 0


def test_concurrent_publishers_serialize(dsn):
    run(dsn)
    with ThreadPoolExecutor(max_workers=3) as pool:
        ids = list(pool.map(lambda _: publish("synthetic", dsn, clock=lambda: NOW), range(3)))
    assert len(set(ids)) == 3
    assert read_snapshot("synthetic", dsn=dsn)["id"] in ids
    assert all(len(read_snapshot("synthetic", sid, dsn)["observations"]) == 1 for sid in ids)


def test_explicit_live_gate_and_historical_order(dsn, monkeypatch):
    monkeypatch.delenv("KURS_ALLOW_LIVE", raising=False)
    with pytest.raises(ValueError, match="KURS_ALLOW_LIVE"):
        ingest("ofb", "no-opt-in", dsn=dsn, live=True)
    run(dsn)
    assert run(dsn, key="older", at=NOW-timedelta(seconds=1))["status"] == "failed"
    assert counts(dsn)["observations"] == 1
