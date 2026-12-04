from datetime import datetime, timedelta, timezone
from decimal import Decimal

import pytest

from kurs.daily import daily_policy
from kurs.domain import quote
from kurs.rate_changes import comparison_window, rate_change

NOW = datetime(2026, 12, 4, 5, tzinfo=timezone.utc)


def observation(id=2, at=NOW, buy='12025', sell='12090', **kw):
    return quote('USD', buy=buy, sell=sell, **kw) | dict(
        id=id, source_id='ofb', bank_id='bank-ofb', retrieved_at=at.isoformat())


def stored(q, **kw):
    return dict(id=q['id'], payload=q, mode='live', status='success',
                historical_policy=daily_policy('ofb')) | kw


def change(q, history, side='buy', now=NOW, **kw):
    return rate_change(q, history, side=side, now=now, **kw)


@pytest.mark.parametrize('current,previous,expected', [
    ('12025', '12000', '25'), ('11990', '12000', '-10'), ('12000', '12000', '0'),
    ('135.125', '135.12', '0.005'), ('135.12', '135.125', '-0.005'),
    ('99999999999999999999.123456789012345679', '99999999999999999999.123456789012345678', '0.000000000000000001'),
])
def test_exact_changes(current, previous, expected):
    q = observation(buy=current, sell=None)
    history = [stored(q), stored(observation(1, NOW-timedelta(days=1), buy=previous, sell=None))]
    result = change(q, history)
    assert result['status'] == 'available'
    assert Decimal(result['delta_uzs']) == Decimal(expected)
    assert result['baseline_date'] == '2026-12-03'
    assert result['current_observation_id'] == 2


def test_latest_valid_side_independently_and_unchanged_observation():
    q = observation()
    history = [stored(q), stored(observation(1, NOW-timedelta(days=1), buy='12000', sell='12100')),
               stored(observation(3, NOW-timedelta(hours=23), buy=None, sell='12090'))]
    assert change(q, history)['delta_uzs'] == '25'
    selling = change(q, history, side='sell')
    assert selling['delta_uzs'] == '0'
    assert selling['baseline_observation_id'] == 3


@pytest.mark.parametrize('mode,status', [('fixture', 'success'), ('live', 'failed'), ('live', 'running')])
def test_only_successful_live_collection(mode, status):
    q, previous = observation(), observation(1, NOW-timedelta(days=1))
    assert change(q, [stored(q), stored(previous, mode=mode, status=status)])['reason'] == 'yesterday_missing'
    assert change(q, [stored(q, mode=mode, status=status), stored(previous)])['reason'] == 'today_not_live'


def test_missing_invalid_and_older_history_are_not_zero():
    q = observation()
    assert change(q, [stored(q)])['reason'] == 'yesterday_missing'
    assert change(q, [stored(q), stored(observation(1, NOW-timedelta(days=2)))])['delta_uzs'] is None
    for old in [observation(1, NOW-timedelta(days=1), buy=None),
                observation(1, NOW-timedelta(days=1), buy='bad'),
                observation(1, NOW-timedelta(days=1), buy='12500')]:
        result = change(q, [stored(q), stored(old)])
        assert result['reason'] == 'yesterday_invalid'
        assert result['baseline_rate'] is None
    assert change(None, [])['reason'] == 'today_side_unavailable'


@pytest.mark.parametrize('field,value', [('bank_id', 'other'), ('currency', 'EUR'),
    ('source_id', 'other'), ('quote_currency', 'USD'), ('definition', 'mobile_conversion'), ('geography', 'other')])
def test_scope_must_match(field, value):
    q = observation()
    old = observation(1, NOW-timedelta(days=1)) | {field: value}
    assert change(q, [stored(q), stored(old)])['reason'] == 'yesterday_missing'


def test_normalized_units_and_historical_validity():
    q = observation(buy='135.125', sell=None)
    old = observation(1, NOW-timedelta(days=1), buy='13512.5', sell=None, nominal='100')
    # This expiry is in the past now, but was valid at retrieval.
    row = stored(old, historical_policy=daily_policy('ofb') | {'freshness_schedule': None, 'ttl_seconds': 60})
    assert change(q, [stored(q), row])['delta_uzs'] == '0.000'
    bad = stored(old | {'source_metadata': {'source_stale': True}})
    assert change(q, [stored(q), bad])['reason'] == 'yesterday_invalid'
    assert change(q, [stored(q), stored(old, historical_policy=None)])['baseline_reasons'] == ['historical_policy_unavailable']


@pytest.mark.parametrize('reason,expected', [('expired', 'today_ineligible'), ('collection_failed', 'today_collection_failed'),
                                           ('side_unavailable', 'today_ineligible')])
def test_retained_current_quotes_cannot_compare(reason, expected):
    q = observation()
    result = change(q, [stored(q), stored(observation(1, NOW-timedelta(days=1)))], current_reasons=[reason])
    assert result['reason'] == expected and result['delta_uzs'] is None
    assert result['baseline_rate'] == '12025'


def test_calendar_midnight_before_nine_and_weekend():
    midnight = datetime(2026, 12, 4, 19, tzinfo=timezone.utc)  # Saturday in Tashkent
    q = observation(at=midnight-timedelta(seconds=1))
    assert change(q, [stored(q)], now=midnight)['reason'] == 'today_not_collected'
    assert change(q, [stored(q)], now=midnight+timedelta(hours=8))['reason'] == 'today_not_collected'
    saturday = observation(3, midnight+timedelta(minutes=1))
    result = change(saturday, [stored(q), stored(saturday)], now=midnight+timedelta(minutes=2))
    assert result['delta_uzs'] == '0'
    assert result['baseline_date'] == '2026-12-04'
    # Sunday does not fall back to Friday when Saturday was missed.
    sunday = observation(4, midnight+timedelta(days=1))
    assert change(sunday, [stored(sunday), stored(q)], now=midnight+timedelta(days=1))['reason'] == 'yesterday_missing'
    assert comparison_window(midnight)[1] == midnight


def test_database_history_and_snapshot_binding(dsn):
    """CI-only disposable database; no network collection or fixture backfill."""
    from kurs.db import connect, jb
    from kurs.snapshots import publish, compare
    with connect(dsn) as c:
        bank = c.execute("SELECT bank_id FROM sources WHERE id='ofb'").fetchone()['bank_id']
        policy_id = c.execute('''INSERT INTO source_policies(source_id,version,created_at,decision_reason,rules)
            VALUES ('ofb','change-test',%s,'isolated CI',%s) RETURNING id''',
            (NOW-timedelta(days=3), jb(daily_policy('ofb')))).fetchone()['id']
        c.execute("UPDATE sources SET active_policy_id=%s WHERE id='ofb'", (policy_id,))

        def insert(key, at, buy, sell='12100', mode='live', finished=None):
            run = c.execute('''INSERT INTO ingestion_runs(source_id,idempotency_key,input_identity,
                started_at,finished_at,retrieved_at,mode,status) VALUES ('ofb',%s,%s,%s,%s,%s,%s,'success') RETURNING id''',
                (key, key, at, finished or at, at, mode)).fetchone()['id']
            q = observation(at=at, buy=buy, sell=sell) | {'bank_id': bank, 'source_url': 'https://example.invalid'}
            return c.execute('''INSERT INTO observations(run_id,source_id,currency,buy,sell,nominal,retrieved_at,payload)
                VALUES (%s,'ofb','USD',%s,%s,1,%s,%s) RETURNING id''',
                (run, q['buy'], q['sell'], at, jb(q))).fetchone()['id']

        insert('previous', NOW-timedelta(days=1), '12000')
        baseline = insert('repeated-unchanged', NOW-timedelta(hours=23), '12000')
        insert('partial', NOW-timedelta(hours=22), None, '12090')
        current = insert('today', NOW, '12025', '12090')
        snapshot = publish(dsn=dsn, clock=lambda: NOW)
        # A newer quote must not leak into a comparison pinned to the earlier snapshot.
        insert('new-today', NOW+timedelta(minutes=1), '12030', '12090')
        # A late historical import must not rewrite that snapshot's baseline.
        insert('late-history', NOW-timedelta(hours=21), '12010', finished=NOW+timedelta(minutes=1))
        result = compare('USD', 'Sotaman', '100', dsn=dsn, snapshot_id=snapshot, now=NOW)
        offer = next(o for o in result['offers'] if o['source_id'] == 'ofb')
        assert offer['observation_id'] == current
        assert offer['change']['current_observation_id'] == current
        assert offer['change']['baseline_observation_id'] == baseline
        assert offer['change']['delta_uzs'] == '25'
        selling = compare('USD', 'Sotib olaman', '1', dsn=dsn, snapshot_id=snapshot, now=NOW)
        assert next(o for o in selling['offers'] if o['source_id'] == 'ofb')['change']['delta_uzs'] == '0'
        c.execute("UPDATE sources SET failure_reason='isolated failure' WHERE id='ofb'")
        failed = compare('USD', 'Sotaman', '1', dsn=dsn, snapshot_id=snapshot, now=NOW)
        item = next(o for o in failed['coverage']['excluded'] if o['source_id'] == 'ofb')
        assert item['change']['reason'] == 'today_collection_failed'
        assert item['change']['delta_uzs'] is None
