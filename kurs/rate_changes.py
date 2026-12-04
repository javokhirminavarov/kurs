"""Calendar-day comparisons of immutable observations, never price-change events."""
from datetime import datetime, time, timedelta
from decimal import Decimal, Inexact, localcontext
from zoneinfo import ZoneInfo

from .domain import exclusion_reasons, instant

ZONE = ZoneInfo('Asia/Tashkent')


def comparison_window(now):
    today = instant(now).astimezone(ZONE).date()
    start = datetime.combine(today, time(), ZONE)
    return start - timedelta(days=1), start, start + timedelta(days=1)


def load_history(conn, snapshot, currency, now):
    """One bounded lookup for every displayed source, including live-run provenance.

    Restrict to runs completed before publication: late imports cannot rewrite the
    baseline of an already displayed snapshot. Policies are evaluated as they were
    at retrieval, with historical expiry evaluated then, not at today's wall clock.
    """
    start, end, _ = comparison_window(now)
    ids = [q['id'] for q in snapshot['observations'] if q['currency'] == currency]
    sources = list(snapshot['source_policies'])
    return conn.execute('''SELECT o.id,o.payload,r.mode,r.status,r.finished_at,
            p.rules AS historical_policy
        FROM observations o JOIN ingestion_runs r ON r.id=o.run_id
        LEFT JOIN LATERAL (
            SELECT rules FROM source_policies WHERE source_id=o.source_id
                AND created_at<=o.retrieved_at ORDER BY created_at DESC,id DESC LIMIT 1
        ) p ON true
        WHERE o.id=ANY(%s) OR (o.source_id=ANY(%s) AND o.currency=%s
            AND o.retrieved_at>=%s AND o.retrieved_at<%s
            AND r.finished_at<=%s AND r.mode='live' AND r.status='success')
        ORDER BY o.retrieved_at DESC,o.id DESC''',
        (ids, sources, currency, start, end, instant(snapshot['created_at']))).fetchall()


def historical_reasons(row, side):
    q, policy = row['payload'], row['historical_policy']
    if not policy:
        return ['historical_policy_unavailable']
    at = instant(q['retrieved_at'])
    expiry = at + timedelta(seconds=policy['ttl_seconds'])
    if policy.get('freshness_schedule'):
        from .daily import next_check
        expiry = next_check(at) + timedelta(minutes=30)
    return exclusion_reasons(q | {'expires_at': expiry.isoformat()}, policy,
                             now=at, side=side, mode='public')


def rate_change(current, history, *, side, now, current_reasons=()):
    start, end, rollover = comparison_window(now)
    result = dict(status='unavailable', reason=None, delta_uzs=None,
                  current_date=end.date().isoformat(), baseline_date=start.date().isoformat(),
                  timezone='Asia/Tashkent', normalized_unit='1', quote_currency='UZS',
                  current_observation_id=current['id'] if current else None,
                  baseline_observation_id=None, baseline_rate=None, baseline_checked_at=None,
                  valid_until=rollover.isoformat())
    # Match normalized UZS / one foreign unit, not the original source nominal.
    # A nominal change from 100 to 1 remains comparable after exact normalization.
    baseline = None
    invalid = []
    candidates = []
    if current:
        scope = ('source_id', 'bank_id', 'currency', 'quote_currency', 'definition', 'geography', 'kind')
        candidates = [r for r in history if r['mode'] == 'live' and r['status'] == 'success'
                      and start <= instant(r['payload']['retrieved_at']) < end
                      and all(r['payload'].get(k) == current.get(k) for k in scope)]
        candidates.sort(key=lambda r: (instant(r['payload']['retrieved_at']), r['id']), reverse=True)
        for row in candidates:
            reasons = historical_reasons(row, side)
            if not reasons:
                baseline = row
                break
            invalid.extend(reasons)
    if baseline:
        result.update(baseline_observation_id=baseline['id'], baseline_rate=baseline['payload'][side],
                      baseline_checked_at=baseline['payload']['retrieved_at'])
    if not current:
        result['reason'] = 'today_side_unavailable'
    elif 'collection_failed' in current_reasons:
        result['reason'] = 'today_collection_failed'
    elif instant(current['retrieved_at']).astimezone(ZONE).date() != end.date():
        result['reason'] = 'today_not_collected'
    elif current_reasons:
        result['reason'] = 'today_ineligible'
    elif not any(r['id'] == current['id'] and r['mode'] == 'live' and r['status'] == 'success' for r in history):
        result['reason'] = 'today_not_live'
    elif not baseline:
        result['reason'] = 'yesterday_invalid' if candidates else 'yesterday_missing'
    else:
        with localcontext() as ctx:
            ctx.prec = 80
            ctx.traps[Inexact] = True
            delta = Decimal(current[side]) - Decimal(baseline['payload'][side])
        result.update(status='available', delta_uzs=format(delta, 'f'))
    result['current_reasons'] = list(current_reasons)
    result['baseline_reasons'] = sorted(set(invalid)) if not baseline else []
    return result


def enrich_changes(result, snapshot, history, now):
    side = 'buy' if result['direction'] == 'Sotaman' else 'sell'
    observations = {q['id']: q for q in snapshot['observations']}
    for item in [*result['offers'], *result['coverage']['excluded']]:
        item['change'] = rate_change(observations.get(item.get('observation_id')), history,
                                    side=side, now=now, current_reasons=item.get('reasons', ()))
    start, end, rollover = comparison_window(now)
    result['change_dates'] = dict(today=end.date().isoformat(), yesterday=start.date().isoformat(),
                                  timezone='Asia/Tashkent', valid_until=rollover.isoformat())
