import hashlib
import json
from decimal import Decimal

import pytest

from kurs.adapters import SOURCES, SchemaError, parse
from kurs.config import ROOT
from kurs.ingest import fixture_capture


@pytest.mark.parametrize("cycle", ["cycle-1", "cycle-2", "cycle-3"])
@pytest.mark.parametrize("source", ['cbu', 'infinbank', 'ofb', 'kapitalbank'])
def test_regression(source, cycle):
    capture = fixture_capture(source, cycle)
    rows = parse(source, capture.body)
    original = json.loads((ROOT / "research/evidence/cycles" / cycle / "normalized.json").read_text(encoding="utf-8"))
    old = {q["currency"]: q for q in original if q["source_id"] == source}
    assert len(rows) == {"kapitalbank": 8, "infinbank": 6, "ofb": 6, "cbu": 74}[source]
    for q in rows:
        prev = old[q["currency"]]
        assert q["original"] == prev["original"]
        for side in ("buy", "sell", "reference"):
            assert q[side] == prev[side + "_uzs_per_unit"]
        assert q["source_time"] == prev["source_time"]
        assert q["source_timezone"] == ('Asia/Tashkent' if source == 'kapitalbank' else None)
        assert q["source_url"] == SOURCES[source][1]
        assert q["body_hash"] == hashlib.sha256(capture.body).hexdigest()
        assert q["adapter_version"]


@pytest.mark.parametrize("source", list(SOURCES))
@pytest.mark.parametrize("body", [b"", b" ", b"[]", b"{}", b"<html>Temporarily unavailable</html>"])
def test_empty_or_changed(source, body):
    with pytest.raises(SchemaError):
        parse(source, body)


def test_schema_drift():
    for source, old, new in [("infinbank", b"Olish", b"Changed"), ("ofb", b"Sotib olish", b"Changed"),
                             ("kapitalbank", b"data-row-key", b"changed-row-key"), ("cbu", b'"Nominal"', b'"Units"')]:
        with pytest.raises(SchemaError):
            parse(source, fixture_capture(source).body.replace(old, new))


def test_review_is_not_numeric_error_and_scale_not_nominal():
    for source in ("ofb", "infinbank"):
        rub = next(q for q in parse(source, fixture_capture(source).body) if q["currency"] == "RUB")
        assert rub["numeric_valid"]
        assert rub["review_flags"] == ["spread_over_25_percent_review"]
    rows = parse("kapitalbank", fixture_capture("kapitalbank").body)
    jpy = next(q for q in rows if q["currency"] == "JPY")
    assert jpy["source_metadata"]["scale"] == 0
    assert jpy["original"]["nominal"] is None
    assert jpy["effective_nominal"] == "1"
    assert jpy["effective_at"].endswith('+05:00')
    cny = next(q for q in rows if q["currency"] == "CNY")
    assert cny["buy"] is cny["sell"] is None


def test_cbu_nominal_and_future_date_preserved():
    rows = parse("cbu", fixture_capture("cbu").body)
    vnd = next(q for q in rows if q["currency"] == "VND")
    assert vnd["original"]["nominal"] == "10"
    assert Decimal(vnd["reference"]) == Decimal("0.465")
    assert vnd["buy"] is vnd["sell"] is None


def test_evidence_integrity_and_inventory():
    inventory = json.loads((ROOT / "research/source-inventory.json").read_text(encoding="utf-8"))
    assert len(inventory) == 35
    checked = 0
    for path in (ROOT / "research/evidence").rglob("*.meta.json"):
        meta = json.loads(path.read_text(encoding="utf-8"))
        if meta.get("sha256"):
            body = path.with_name(path.name.replace(".meta.json", ".body")).read_bytes()
            assert hashlib.sha256(body).hexdigest() == meta["sha256"]
            assert len(body) == meta["bytes"]
            checked += 1
    assert checked == 117
