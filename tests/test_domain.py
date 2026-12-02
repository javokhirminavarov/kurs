from datetime import datetime, timedelta, timezone
from decimal import Decimal

import pytest

from kurs.domain import amount_value, calculate, exclusion_reasons, quote
from kurs.seed import policy

NOW = datetime(2026, 12, 2, 8, tzinfo=timezone.utc)


def q(**kwargs):
    return quote("USD", **({"buy": "12000", "sell": "12100"} | kwargs)) | dict(
        id=1, bank_id="synthetic-a", source_id="synthetic-a", source_url="https://example.invalid",
        retrieved_at=NOW.isoformat(), expires_at=(NOW + timedelta(minutes=15)).isoformat())


def reasons(row, side="buy", rules=None, now=NOW, mode="synthetic"):
    return exclusion_reasons(row, rules or policy("synthetic-a", True), now=now, side=side, mode=mode)


def test_decimal_policy():
    row = q(buy="123.45", sell="124.5", nominal="10", original_nominal="10")
    assert row["buy"] == "12.345"
    assert row["original"]["nominal"] == "10"
    assert "invalid_buy" in q(buy="1", nominal="3")["numeric_issues"]
    assert "invalid_buy" in q(buy="0.0000000000000000001")["numeric_issues"]
    assert "invalid_buy" in q(buy="100000000000000000000")["numeric_issues"]


@pytest.mark.parametrize("raw", ["0", "-1", "NaN", "Infinity", "-Infinity", "1e3", "1000000001", "0.0000001", None, "", "1,000", True, 1.1])
def test_unsupported_amount(raw):
    with pytest.raises(ValueError):
        amount_value(raw)


@pytest.mark.parametrize("raw", ["0", "-1", "NaN", "Infinity", "garbage", "12 34"])
def test_invalid_one_side_does_not_poison_other(raw):
    row = q(buy=raw)
    assert row["buy"] is None
    assert "numeric_invalid" in reasons(row)
    assert reasons(row, "sell") == []


def test_missing_sides_review_and_spread_policy():
    row = q(buy=None)
    assert reasons(row) == ["side_unavailable"]
    assert reasons(row, "sell") == []
    wide = q(buy="90", sell="150")
    assert wide["numeric_valid"]
    assert reasons(wide) == ["review_hold"]
    assert reasons(wide, rules=policy("synthetic-a", True) | {"hold_reviews": False}) == []
    assert "numeric_invalid" in reasons(q(buy="13000"))


def test_freshness_boundaries_and_time_uncertainty():
    row = q()
    assert "expired" in reasons(row, now=NOW + timedelta(minutes=15))
    assert "future_retrieval" in reasons(row, now=NOW - timedelta(seconds=1))
    assert "future_effective" in reasons(q(effective_at=(NOW + timedelta(seconds=1)).isoformat()))
    assert reasons(q(effective_at=NOW.isoformat())) == []
    assert "effective_timezone_unresolved" in reasons(q(source_time="2026-12-02T13:00:00", source_time_precision="datetime_without_offset"))
    assert "future_effective" in reasons(q(source_time="03.12.2026", source_time_precision="effective_date"))
    assert "source_date_stale" in reasons(q(source_time="01.12.2026", source_time_precision="effective_date"), rules=policy("synthetic-a", True) | {"require_current_date": True})


def test_independent_scope_and_distribution():
    assert reasons(q(), mode="public") == ["distribution_ineligible"]
    assert "distribution_ineligible" in reasons(q(), rules=policy("infinbank"), mode="research")
    assert "scope_mismatch" in reasons(q(definition="mobile_conversion"))
    assert "scope_mismatch" in reasons(q(geography="branch-1"))
    assert "reference_not_offer" in reasons(q(kind="reference", reference="20000"))


def test_direction_ties_exact_totals():
    a = q()
    b = q(buy="12050", sell="12080") | {"id": 2, "bank_id": "synthetic-b", "source_id": "synthetic-b"}
    c = b | {"id": 3, "bank_id": "synthetic-c", "source_id": "synthetic-c", "sell": "12120"}
    policies = {x["source_id"]: policy(x["source_id"], True) for x in [a, b, c]}
    args = dict(snapshot_id="example", now=NOW, currency="USD", amount="100.25", mode="synthetic")
    result = calculate([c, a, b], policies, direction="Sotaman", **args)
    assert result["best_bank_ids"] == ["synthetic-b", "synthetic-c"]
    assert Decimal(result["offers"][0]["total_uzs"]) == Decimal("1208012.50")
    assert calculate([c, a, b], policies, direction="Sotib olaman", **args)["best_bank_ids"] == ["synthetic-b"]
    tiny = calculate([a], policies, direction="Sotaman", **(args | {"amount": "0.000001"}))
    assert tiny["offers"][0]["display_total_uzs"] == "0.01"
    assert Decimal(tiny["offers"][0]["total_uzs"]) == Decimal("0.012")


def test_full_numeric_precision_controls_ranking():
    a = q(buy="12345678901234567890.123456789012345671", sell="12345678901234567891")
    b = q(buy="12345678901234567890.123456789012345672", sell="12345678901234567891") | {
        "id": 2, "bank_id": "synthetic-b", "source_id": "synthetic-b"}
    policies = {x["source_id"]: policy(x["source_id"], True) for x in [a, b]}
    result = calculate([a, b], policies, snapshot_id="precision", now=NOW, currency="USD", amount="1",
                       direction="Sotaman", mode="synthetic")
    assert result["best_bank_ids"] == ["synthetic-b"]
    assert result["offers"][0]["total_uzs"] == "12345678901234567890.123456789012345672"
