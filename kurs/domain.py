"""Decimal and eligibility policy. No database or network dependencies.

Extraction patterns and decimal lexical rules are promoted from research/probe.py
and research/normalize.py; research files remain unchanged as original evidence.
"""
import hashlib
import json
import re
from datetime import datetime, timezone
from decimal import Decimal, Inexact, InvalidOperation, localcontext, ROUND_HALF_UP
from zoneinfo import ZoneInfo

POLICY_VERSION = "core-v1"
ADAPTER_VERSION = "daily-1.0"
MISSING = {"", "-", "—", "n/a"}


def utcnow():
    return datetime.now(timezone.utc)


def instant(value):
    value = datetime.fromisoformat(value) if isinstance(value, str) else value
    if not isinstance(value, datetime) or value.tzinfo is None:
        raise ValueError("timezone-aware instant required")
    return value


def jsonable(value):
    if isinstance(value, dict):
        return {k: jsonable(v) for k, v in value.items()}
    if isinstance(value, (list, tuple)):
        return [jsonable(v) for v in value]
    if isinstance(value, Decimal):
        return format(value, "f")
    if isinstance(value, datetime):
        return value.isoformat()
    return value


def digest(value):
    return hashlib.sha256(json.dumps(jsonable(value), sort_keys=True, ensure_ascii=False,
                                     separators=(",", ":")).encode()).hexdigest()


def number(raw):
    if raw is None or isinstance(raw, str) and raw.strip() in MISSING:
        return None
    if isinstance(raw, bool) or not isinstance(raw, (str, int, Decimal)):
        raise ValueError("decimal string required; binary floats prohibited")
    value = str(raw).strip()
    if len(value) > 100 or not re.fullmatch(
        r"[+-]?(?:[0-9]+|[0-9]{1,3}(?:[ \u00a0\u202f][0-9]{3})+)(?:\.[0-9]+)?", value
    ):
        raise ValueError("malformed decimal")
    result = Decimal(re.sub(r"[ \u00a0\u202f]", "", value))
    if not result.is_finite():
        raise ValueError("non-finite decimal")
    return result


def normalized(raw, nominal):
    """NUMERIC(38,18): exact division only. Never silently round a rate."""
    parsed = number(raw)
    if parsed is None:
        return None
    if parsed <= 0:
        raise ValueError("non-positive rate")
    with localcontext() as ctx:
        ctx.prec = 80
        ctx.traps[Inexact] = True
        result = parsed / nominal
        result.quantize(Decimal("1e-18"))
        if result >= Decimal("1e20"):
            raise ValueError("rate outside NUMERIC(38,18)")
        return format(result, "f")


def quote(currency, *, buy=None, sell=None, reference=None, nominal="1",
          original_nominal=None, nominal_basis="source_explicit", kind="commercial",
          source_time=None, source_time_precision=None, source_timezone=None,
          effective_at=None, source_metadata=None,
          definition="retail_exchange_office", geography="bank_publication"):
    issues, review = [], []
    unit = None
    try:
        unit = number(nominal)
        if unit is None or unit <= 0 or unit >= Decimal("1e20"):
            raise ValueError("invalid nominal")
        with localcontext() as ctx:
            ctx.prec = 80
            ctx.traps[Inexact] = True
            unit.quantize(Decimal("1e-18"))
    except (ValueError, Inexact, InvalidOperation):
        issues.append("invalid_nominal")
        unit = None
    if not isinstance(currency, str) or not re.fullmatch("[A-Z]{3}", currency):
        raise ValueError("invalid currency schema")
    q = dict(currency=currency, kind=kind, quote_currency="UZS",
             original=jsonable(dict(buy=buy, sell=sell, reference=reference, nominal=original_nominal)),
             effective_nominal=format(unit, "f") if unit else None, nominal_basis=nominal_basis,
             source_time=source_time, source_time_precision=source_time_precision,
             source_timezone=source_timezone,
             effective_at=instant(effective_at).isoformat() if effective_at else None,
             definition=definition, geography=geography, source_metadata=jsonable(source_metadata or {}))
    for label, raw in [("buy", buy), ("sell", sell), ("reference", reference)]:
        value = None
        try:
            if unit is not None:
                value = normalized(raw, unit)
        except (ValueError, Inexact, InvalidOperation):
            issues.append("invalid_" + label)
        q[label] = value
    if q["buy"] is not None and q["sell"] is not None:
        bid, ask = Decimal(q["buy"]), Decimal(q["sell"])
        if bid > ask:
            issues.append("buy_exceeds_sell")
        else:
            with localcontext() as ctx:
                ctx.prec = 80
                if ask - bid > ask * Decimal("0.25"):
                    review.append("spread_over_25_percent_review")
    if not any(q[side] for side in ("buy", "sell", "reference")):
        review.append("no_available_sides")
    q["numeric_issues"] = issues
    q["numeric_valid"] = not issues
    q["review_flags"] = review
    return q


def amount_value(raw):
    amount = number(raw)
    if amount is None or not Decimal("0") < amount <= Decimal("1000000000"):
        raise ValueError("amount must be positive and at most 1000000000")
    if amount.as_tuple().exponent < -6:
        raise ValueError("amount supports at most six decimal places")
    return amount


def exclusion_reasons(q, policy, *, now, side, mode):
    """Independent validity, comparability, freshness, review and distribution axes."""
    now = instant(now)
    reasons = []
    if q.get('collection_failed') or any('collection_failed' in r for r in q.get('frozen_reasons', {}).values()):
        reasons.append('collection_failed')
    if policy.get('comparable') is False:
        reasons.append('product_not_comparable')
    if q.get('source_metadata', {}).get('source_stale'):
        reasons.append('source_date_stale')
    if q["kind"] != "commercial":
        reasons.append("reference_not_offer")
    issues = q["numeric_issues"]
    if any(i in issues for i in ("invalid_nominal", "buy_exceeds_sell", "invalid_" + side)):
        reasons.append("numeric_invalid")
    if q[side] is None:
        reasons.append("side_unavailable")
    for axis in ("product", "unit", "geography"):
        if not policy[axis + "_approved"]:
            reasons.append(axis + "_unapproved")
    if q["definition"] != policy["product"] or q["geography"] != policy["geography"]:
        reasons.append("scope_mismatch")
    if q["review_flags"] and policy["hold_reviews"]:
        reasons.append("review_hold")
    expected = "synthetic_only" if mode == "synthetic" else "public"
    if policy["distribution"] != expected:
        reasons.append("distribution_ineligible")
    if instant(q["retrieved_at"]) > now:
        reasons.append("future_retrieval")
    if not q.get("expires_at") or instant(q["expires_at"]) <= now:
        reasons.append("expired")
    if q.get("effective_at") and instant(q["effective_at"]) > now:
        reasons.append("future_effective")
    precision = q.get("source_time_precision")
    if policy.get('daily_source_date') and precision == 'datetime' and q.get('effective_at'):
        zone = ZoneInfo(policy['calendar_zone'])
        if instant(q['effective_at']).astimezone(zone).date() < instant(q['retrieved_at']).astimezone(zone).date():
            reasons.append('source_date_stale')
    if precision == "datetime_without_offset" and not q.get("effective_at"):
        reasons.append("effective_timezone_unresolved")
    if precision == "effective_date":
        try:
            date = datetime.strptime(q["source_time"], "%d.%m.%Y").date()
            today = now.astimezone(ZoneInfo(policy["calendar_zone"])).date()
            checked_date = instant(q['retrieved_at']).astimezone(ZoneInfo(policy['calendar_zone'])).date() if policy.get('daily_source_date') else today
            if date > today:
                reasons.append("future_effective")
            elif policy["require_current_date"] and date != checked_date:
                reasons.append("source_date_stale")
        except (ValueError, TypeError):
            reasons.append("source_date_invalid")
    return sorted(set(reasons))


def calculate(rows, policies, *, snapshot_id, now, currency, direction, amount, mode):
    if direction not in ("Sotaman", "Sotib olaman"):
        raise ValueError("direction must be Sotaman or Sotib olaman")
    qty = amount_value(amount)
    side = "buy" if direction == "Sotaman" else "sell"
    offers, excluded = [], []
    commercial = [q for q in rows if q["kind"] == "commercial"]
    for source, policy in sorted(policies.items()):
        if policy["kind"] != "commercial":
            continue
        candidates = [q for q in commercial if q["source_id"] == source and q["currency"] == currency]
        if not candidates:
            excluded.append(dict(source_id=source, reasons=["currency_unavailable"]))
        for q in candidates:
            reasons = exclusion_reasons(q, policy, now=now, side=side, mode=mode)
            if reasons:
                excluded.append(dict(source_id=source, observation_id=q["id"], reasons=reasons))
                continue
            with localcontext() as ctx:
                ctx.prec = 80
                total = qty * Decimal(q[side])
                display = total.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
            offers.append(dict(bank_id=q["bank_id"], source_id=source, observation_id=q["id"],
                               rate=str(q[side]), total_uzs=format(total, "f"),
                               display_total_uzs=format(display, ".2f"),
                               checked_at=q["retrieved_at"], expires_at=q["expires_at"],
                               source_time=q["source_time"], source_time_precision=q["source_time_precision"],
                               source_timezone=q["source_timezone"], source_url=q["source_url"],
                               review_flags=q["review_flags"], conditions=q.get('source_metadata', {}).get('conditions'),
                               age_seconds=max(0, int((now - instant(q["retrieved_at"])).total_seconds()))))
    # Compare Decimals directly: negation/multiplication under the default
    # 28-digit context could round a 38-digit NUMERIC sort key.
    offers.sort(key=lambda q: q["bank_id"])
    offers.sort(key=lambda q: Decimal(q["rate"]), reverse=side == "buy")
    for q in offers:
        q["is_best"] = Decimal(q["rate"]) == Decimal(offers[0]["rate"])
        with localcontext() as ctx:
            ctx.prec = 80
            difference = abs(Decimal(q["total_uzs"]) - Decimal(offers[0]["total_uzs"]))
            q["difference_uzs"] = format(difference, "f")
            q["display_difference_uzs"] = format(difference.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP), ".2f")
    return jsonable(dict(snapshot_id=snapshot_id, calculated_at=now, policy_version=POLICY_VERSION,
                         data_kind="synthetic" if mode == "synthetic" else "real_research" if mode == "research" else "public",
                         amount=format(qty, "f"), currency=currency, direction=direction,
                         winner_description="Best among eligible covered banks",
                         offers=offers, best_bank_ids=[q["bank_id"] for q in offers if q["is_best"]],
                         coverage=dict(eligible_banks=len({q["bank_id"] for q in offers}),
                                       covered_sources=len([p for p in policies.values() if p["kind"] == "commercial"]),
                                       excluded=excluded),
                         freshness=dict(checked_at_label="Source checked at; not bank update time",
                                        next_expiry=min((q["expires_at"] for q in offers), default=None))))
