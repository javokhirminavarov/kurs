from decimal import Decimal

from fastapi.testclient import TestClient

from kurs.api import create_local_app as create_app
from kurs.branches import import_branches
from kurs.ingest import demo, fixture_capture, ingest
from kurs.snapshots import publish
from kurs.domain import quote
from datetime import datetime, timedelta, timezone


def test_read_api_contract(dsn):
    demo(dsn)
    sid = publish("synthetic", dsn)
    for source in ("cbu", "infinbank", "ofb", "kapitalbank"):
        assert ingest(source, "capture", dsn=dsn, capture=fixture_capture(source))["status"] == "success"
    publish("public", dsn)
    import_branches(dsn)
    client = TestClient(create_app(dsn))
    assert client.get("/health").status_code == 200
    assert client.get("/ready").status_code == 200
    params = dict(currency="USD", amount="100.25", direction="Sotaman", mode="synthetic", snapshot_id=sid)
    result = client.get("/compare", params=params)
    assert result.status_code == 200, result.text
    data = result.json()
    assert data["snapshot_id"] == sid and data["data_kind"] == "synthetic"
    assert data["best_bank_ids"] == ["synthetic-b", "synthetic-c"]
    assert isinstance(data["offers"][0]["rate"], str)
    assert Decimal(data["offers"][0]["total_uzs"]) == Decimal("1208012.50")
    assert data["snapshot_created_at"]
    assert data["offers"][0]["bank_name"] == "SYNTHETIC demonstration bank b"
    assert data["offers"][0]["display_difference_uzs"] == "0.00"
    assert data["offers"][-1]["display_difference_uzs"] == "5012.50"
    assert data["source_health"]["failed_sources"] == []
    assert client.get("/compare", params=params | {"direction": "Sotib olaman"}).json()["best_bank_ids"] == ["synthetic-b"]
    assert client.get("/compare", params=params | {"mode": "public"}).status_code == 404
    assert not client.get("/compare", params={k: v for k, v in params.items() if k != "snapshot_id"} | {"mode": "public"}).json()["offers"]
    for amount in ("0", "-1", "NaN", "Infinity", "1e3", "1000000001", "0.0000001"):
        assert client.get("/compare", params=params | {"amount": amount}).status_code == 422
    assert client.get("/compare", params=params | {"currency": "XYZ"}).status_code == 422
    assert client.get("/compare", params=params | {"direction": "buy"}).status_code == 422
    assert client.get("/compare", params=params | {"snapshot_id": "bad"}).status_code == 422
    assert client.get("/currencies", params={"mode": "synthetic"}).json()["currencies"][0]["Sotaman"]["eligible_banks"] == 3
    snap = client.get("/snapshots/latest", params={"mode": "synthetic"}).json()
    assert snap["id"] == sid
    assert "current_exclusions" in snap["observations"][0]
    ref = client.get("/reference-rates").json()
    assert ref["kind"] == "reference" and len(ref["rates"]) == 74
    assert all(r["buy"] is r["sell"] is None for r in ref["rates"])
    assert len(client.get("/branches", params={"city": "Tashkent", "bank": "cbu-69"}).json()["records"]) == 28
    unknown = client.get("/branches", params={"bank": "cbu-75"}).json()["records"]
    assert unknown and all(b["bank_name"] and b["phone"] is None and b["stock"] is None for b in unknown)
    assert all(b["verified_branch_quote"] is None and b["review_flags"] for b in unknown)
    assert client.get("/sources").status_code == client.get("/reports/pilot").status_code == 200
    history = client.get("/sources/synthetic-a/history").json()["history"]
    assert len(history) == 1 and history[0]["baseline"] is True
    assert len(client.get("/sources/ofb/runs").json()["runs"]) == 1


def test_empty_and_database_unavailable():
    client = TestClient(create_app("postgresql://nobody@127.0.0.1:1/missing?connect_timeout=1"))
    assert client.get("/health").status_code == 200
    assert client.get("/ready").status_code == 503


def test_frontend_contract_missing_side_partial_failure_and_expiry(dsn, monkeypatch):
    # Actual PostgreSQL observations and API; only the clock is controlled.
    now = datetime.now(timezone.utc)
    for source, buy, sell in [("synthetic-a", "12000.125", "12100"),
                              ("synthetic-b", None, "12090")]:
        assert ingest(source, "ui-contract", dsn=dsn, clock=lambda: now,
                      synthetic_rows=[quote("USD", buy=buy, sell=sell)])["status"] == "success"
    assert ingest("synthetic-a", "failed-check", dsn=dsn, clock=lambda: now + timedelta(seconds=1), synthetic_rows=[])["status"] == "failed"
    publish("synthetic", dsn, clock=lambda: now + timedelta(seconds=2))
    monkeypatch.setattr("kurs.snapshots.utcnow", lambda: now + timedelta(seconds=2))
    client = TestClient(create_app(dsn))
    params = dict(currency="USD", amount="0.000001", direction="Sotaman", mode="synthetic")
    data = client.get("/compare", params=params).json()
    assert data["coverage"]["eligible_banks"] == 0
    assert data["coverage"]["covered_sources"] == 3
    assert data["source_health"]["failed_sources"] == ["synthetic-a"]
    assert data['offers'] == []
    retained = next(r for r in data['coverage']['excluded'] if r['source_id'] == 'synthetic-a')
    assert 'collection_failed' in retained['reasons']
    assert retained['retained_rate'] == '12000.125'
    assert any("side_unavailable" in row["reasons"] for row in data["coverage"]["excluded"])
    assert client.get("/compare", params=params | {"direction": "Sotib olaman"}).json()["best_bank_ids"] == ["synthetic-b"]
    expires = retained['source']['expires_at']
    assert datetime.fromisoformat(expires) == now + timedelta(minutes=15)
    monkeypatch.setattr("kurs.snapshots.utcnow", lambda: now + timedelta(minutes=15))
    expired = client.get("/compare", params=params).json()
    assert expired["offers"] == [] and expired["best_bank_ids"] == []
    assert expired["freshness"]["next_expiry"] is None
