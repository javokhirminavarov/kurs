"""Daily parser, timestamp, ranking and retry checks; DB cases run only in CI."""
import hashlib
import json
from datetime import datetime, timedelta, timezone
from decimal import Decimal
from pathlib import Path

import pytest

from kurs.adapters import parse
from kurs.bank_adapters import CATALOG
from kurs.daily import daily_policy, next_check, run
from kurs.domain import calculate, exclusion_reasons


@pytest.mark.parametrize('raw,expected', [
    ('ValueError: HTTP 403', 'HTTP 403'),
    ('ValueError: ConnectTimeout: private connection detail', 'ConnectTimeout'),
    ('SchemaError: private response detail', 'SchemaError'),
    ('unknown private detail', 'collection_failed'),
])
def test_public_failure_summary_does_not_expose_raw_errors(raw, expected):
    from kurs.status import failure_summary
    assert failure_summary(raw) == expected

EVIDENCE = Path(__file__).resolve().parents[1] / 'research/evidence/daily-review'
NOW = datetime(2026, 12, 3, 12, tzinfo=timezone.utc)
# Independently transcribed from the official cash tables/feeds at capture.
USD = {
    'anorbank': ('12030', '12090'), 'nbu': ('12030', '12100'),
    'asakabank': ('12020', '12080'), 'infinbank': ('12020', '12100'),
    'brb': ('12020', '12110'), 'hayotbank': ('12010', '12070'),
    'universalbank': ('12010', '12100'), 'trastbank': ('12010', '12100'),
    'asiaalliance': ('12005', '12065'), 'openbank': ('12005', '12085'),
    'agrobank': ('12000', '12090'), 'ipakyuli': ('12000', '12100'),
    'ofb': ('12000', '12100'), 'tengebank': ('12000', '12100'),
    'mkbank': ('12000', '12110'), 'garantbank': ('11995', '12095'),
    'octobank': ('11990', '12060'), 'aloqabank': ('11990', '12070'),
    'kapitalbank': ('11995', '12075'), 'xalqbank': ('11990', '12070'),
    'ipotekabank': ('11990', '12070'), 'ziraatbank': ('11990', '12100'),
    'poytaxtbank': ('11990', '12100'), 'apexbank': ('11990', '12100'),
    'sqb': ('11990', '12100'), 'turonbank': ('11990', '12100'),
    'kdbbank': ('11990', '12110'), 'hamkorbank': ('11990', '12110'),
    'davrbank': ('11950', '12060'),
}


def captured(sid):
    return parse(sid, (EVIDENCE / (CATALOG[sid]['fixture']+'.body')).read_bytes())


def observation(sid, currency='USD'):
    q = next(q for q in captured(sid) if q['currency'] == currency)
    return q | dict(id=1, retrieved_at=NOW.isoformat(), expires_at=(next_check(NOW)+timedelta(minutes=30)).isoformat())


@pytest.mark.parametrize('sid', CATALOG)
def test_official_capture(sid):
    key = CATALOG[sid]['fixture']
    body = (EVIDENCE / (key+'.body')).read_bytes()
    meta = json.loads((EVIDENCE / (key+'.json')).read_text('utf-8'))
    assert hashlib.sha256(body).hexdigest() == meta['sha256']
    q = observation(sid)
    assert (Decimal(q['buy']), Decimal(q['sell'])) == tuple(map(Decimal, USD[sid]))
    assert q['numeric_valid']
    assert q['source_metadata']['conditions']


def test_complete_roster_and_missing_sides():
    roster = json.loads((EVIDENCE.parents[1] / 'qulaykurs-banks.json').read_text('utf-8'))
    assert len(CATALOG) == len(roster) == 29
    assert {b['qulay_slug'] for b in CATALOG.values()} == set(roster)
    for sid in ('asakabank', 'sqb', 'mkbank', 'agrobank', 'universalbank'):
        rub = observation(sid, 'RUB')
        assert rub['buy'] is None and Decimal(rub['sell']) > 0
    assert observation('kdbbank', 'RUB')['sell'] is None
    assert not any(q['currency'] == 'RUB' for q in captured('ziraatbank'))


def test_scale_direction_and_selected_products():
    q = observation('hamkorbank')
    assert Decimal(q['buy']) == 11990  # excludes >=10k and app 12000
    assert observation('ipakyuli')['buy'] == '12000'  # cash, not app
    assert observation('poytaxtbank')['buy'] == '11990'  # Tashkent, not Bukhara
    args = dict(snapshot_id='test', now=NOW, currency='USD', amount='100.25', mode='public')
    for direction, rate in [('Sotaman', '11990'), ('Sotib olaman', '12110')]:
        result = calculate([q], {'hamkorbank': daily_policy('hamkorbank')}, direction=direction, **args)
        assert Decimal(result['offers'][0]['total_uzs']) == Decimal(rate)*Decimal('100.25')


def test_daily_expiry_failure_old_source_and_app_exclusion():
    q = observation('ofb')
    p = daily_policy('ofb')
    reasons = lambda row, at: exclusion_reasons(row, p, now=at, side='buy', mode='public')
    assert reasons(q, NOW+timedelta(hours=12)) == []  # survives midnight and 30 minutes
    assert 'expired' in reasons(q, datetime(2026,12,4,4,30,tzinfo=timezone.utc))
    assert 'collection_failed' in reasons(q | {'collection_failed': True}, NOW)
    assert 'collection_failed' in reasons(q | {'frozen_reasons': {'buy':['collection_failed']}}, NOW)
    for sid, currency in [('davrbank','USD'), ('universalbank','EUR'), ('universalbank','RUB')]:
        row = observation(sid,currency)
        assert 'source_date_stale' in exclusion_reasons(row,daily_policy(sid),now=NOW,side='sell',mode='public')
    assert 'product_not_comparable' in exclusion_reasons(observation('openbank'),daily_policy('openbank'),now=NOW,side='buy',mode='public')
    old = observation('xalqbank','EUR')
    assert old['source_time'] == '19.11.2026 09:00:00'  # effective-from, not relabelled
    assert old['retrieved_at'] == NOW.isoformat()


def test_daily_job_restart_failure_and_publication(dsn, monkeypatch):
    from kurs.ingest import Capture, ingest, fixture_capture
    from kurs.snapshots import compare
    from kurs.db import connect
    monkeypatch.setenv('KURS_ALLOW_LIVE', '1')
    calls = []
    now = [NOW]
    def fetch(sid):
        calls.append(sid)
        if now[0] > NOW and sid == 'ofb':
            return Capture(b'failed', now[0], 503, '3600')
        body = fixture_capture('cbu').body if sid == 'cbu' else (EVIDENCE / (CATALOG[sid]['fixture']+'.body')).read_bytes()
        return Capture(body, now[0])
    collect = lambda sid,key,**kw: ingest(sid,key,fetcher=fetch,**kw)
    kw = dict(dsn=dsn,clock=lambda:now[0],ingest_fn=collect)
    first = run(**kw)
    assert all(r['status']=='success' for r in first['sources'].values())
    assert len(calls)==30
    run(**kw)
    assert len(calls)==30  # restart cannot repeat a day's requests
    public = compare('USD','Sotaman','100',dsn=dsn,now=NOW,public_only=True)
    assert public['coverage']['covered_sources']==29
    assert public['coverage']['eligible_banks']==27
    with connect(dsn) as conn:
        assert conn.execute("SELECT count(*) AS n FROM source_policies WHERE version='daily-public-v1'").fetchone()['n']==30
    now[0] += timedelta(days=1)
    run(**kw)
    public = compare('USD','Sotaman','100',dsn=dsn,now=now[0],public_only=True)
    retained = next(q for q in public['coverage']['excluded'] if q['source_id']=='ofb')
    assert 'collection_failed' in retained['reasons']
    assert retained['retained_rate']=='12000'
    assert retained['source']['checked_at']==NOW.isoformat()
