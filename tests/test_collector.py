"""Only isolated CI PostgreSQL; fake HTTP, genuine scheduler/ingestion/publication."""
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
import threading

import pytest
from fastapi.testclient import TestClient

from kurs.api import create_app
from kurs.collector import initialize, tick, report
from kurs.db import connect
from kurs.ingest import Capture, fixture_capture, ingest
from kurs.snapshots import publish, read_snapshot
from kurs.status import references

NOW = datetime(2026,12,3,10,tzinfo=timezone.utc)


def harness(dsn, monkeypatch, sources=('cbu','ofb','kapitalbank','infinbank')):
    monkeypatch.setenv('KURS_ALLOW_LIVE','1')
    now, calls = [NOW], []
    def fetch(source):
        calls.append(source)
        return Capture(fixture_capture(source).body,now[0])
    def collect(source,key,**kwargs):
        return ingest(source,key,fetcher=fetch,**kwargs)
    initialize('pilot',sources,2,4500,dsn=dsn,clock=lambda:now[0])
    return now,calls,dict(dsn=dsn,clock=lambda:now[0],ingest_fn=collect)


def test_schedule_publication_bounds_and_restart(dsn,monkeypatch):
    now,calls,kw = harness(dsn,monkeypatch)
    assert tick('pilot',**kw) == 'running'
    assert len(calls) == 4
    assert len(references(dsn,clock=lambda:now[0])['rates']) == 74
    assert read_snapshot('public',dsn=dsn,public_only=True)['observations'] == []
    assert len(read_snapshot('research',dsn=dsn)['observations']) == 94
    initialize('pilot',['ofb','cbu','kapitalbank','infinbank'],2,4500,dsn=dsn,clock=lambda:now[0])
    tick('pilot',**kw)
    assert len(calls) == 4
    now[0] += timedelta(seconds=300)
    tick('pilot',**kw)
    assert calls.count('kapitalbank') == 2 and len(calls) == 5
    now[0] += timedelta(seconds=300)
    tick('pilot',**kw)
    assert len(calls) == 7
    now[0] = NOW+timedelta(seconds=3600)
    assert tick('pilot',**kw) == 'complete'
    assert sum(r['requests'] for r in report('pilot',dsn)['counts']) == 8
    now[0] += timedelta(days=1)
    assert tick('pilot',**kw) == 'complete' and len(calls) == 8
    assert references(dsn,clock=lambda:now[0])['collection_stale']
    client=TestClient(create_app(dsn))
    assert client.get('/snapshots/latest?mode=research').status_code == 422
    sid=read_snapshot('research',dsn=dsn)['id']
    assert client.get('/snapshots/'+sid).status_code == 404
    assert client.get('/sources/ofb/runs').status_code == 404
    assert client.get('/compare?currency=USD&amount=1').json()['offers'] == []


def test_concurrent_instances_and_crash_after_ingestion(dsn,monkeypatch):
    now,calls,kw=harness(dsn,monkeypatch,('cbu',))
    entered,release=threading.Event(),threading.Event()
    original=kw['ingest_fn']
    class Crash(BaseException): pass
    def crash(*a,**k):
        result=original(*a,**k)
        entered.set()
        assert release.wait(10)
        raise Crash()
    with ThreadPoolExecutor(2) as pool:
        first=pool.submit(tick,'pilot',**(kw|dict(ingest_fn=crash)))
        assert entered.wait(10)
        assert tick('pilot',**kw)=='busy'
        release.set()
        with pytest.raises(Crash): first.result()
    tick('pilot',**kw)
    assert len(calls)==1
    assert report('pilot',dsn)['schedules'][0]['completed_cycles']==1


def test_failed_publication_recovers_without_refetch(dsn,monkeypatch):
    now,calls,kw=harness(dsn,monkeypatch,('cbu',))
    def fail(*a,**k): raise RuntimeError('publication unavailable')
    with pytest.raises(RuntimeError): tick('pilot',**(kw|dict(publish_fn=fail)))
    assert not references(dsn)['rates']
    tick('pilot',**kw)
    assert len(calls)==1 and len(references(dsn,clock=lambda:now[0])['rates'])==74


def test_failure_isolation_retry_backoff_and_deadline(dsn,monkeypatch):
    now,calls,kw=harness(dsn,monkeypatch,('ofb','cbu'))
    def fetch(source):
        calls.append(source)
        return Capture(b'unavailable',now[0],503,'7200') if source=='ofb' else Capture(fixture_capture(source).body,now[0])
    kw['ingest_fn']=lambda s,k,**args:ingest(s,k,fetcher=fetch,**args)
    tick('pilot',**kw)
    assert len(calls)==2 and len(references(dsn,clock=lambda:now[0])['rates'])==74
    now[0]+=timedelta(seconds=600)
    tick('pilot',**kw)
    assert len(calls)==2
    now[0]+=timedelta(seconds=4000)
    assert tick('pilot',**kw)=='expired' and len(calls)==2


def test_reference_nominal_invalid_latest_and_expiry(dsn):
    import json
    body=lambda rate,date:json.dumps([dict(Ccy=c,Rate=rate,Nominal='10',Date=date) for c in ('USD','EUR','RUB')]).encode()
    ingest('cbu','first',dsn=dsn,capture=Capture(body('6.54','03.12.2026'),NOW))
    assert not references(dsn)['rates']
    publish('public',dsn,clock=lambda:NOW)
    assert references(dsn,clock=lambda:NOW)['rates'][0]['reference']=='0.654'
    assert references(dsn,clock=lambda:NOW+timedelta(hours=6))['collection_stale']
    ingest('cbu','future',dsn=dsn,capture=Capture(body('6.55','04.12.2026'),NOW+timedelta(seconds=1)))
    publish('public',dsn,clock=lambda:NOW+timedelta(seconds=2))
    assert references(dsn,clock=lambda:NOW+timedelta(seconds=2))['rates']==[]
    ingest('cbu','invalid',dsn=dsn,capture=Capture(body('-1','03.12.2026'),NOW+timedelta(seconds=3)))
    publish('public',dsn,clock=lambda:NOW+timedelta(seconds=4))
    assert references(dsn,clock=lambda:NOW+timedelta(seconds=4))['rates']==[]


def test_allowlist_and_immutable_budget(dsn):
    with pytest.raises(ValueError): initialize('x',['synthetic-a'],2,100,dsn=dsn)
    initialize('x',['cbu'],2,4500,dsn=dsn)
    with pytest.raises(ValueError): initialize('x',['cbu'],3,4500,dsn=dsn)


def test_shutdown_stops_before_next_source_and_publishes(dsn,monkeypatch):
    now,calls,kw=harness(dsn,monkeypatch)
    stop=threading.Event()
    original=kw['ingest_fn']
    def collect(*a,**k):
        result=original(*a,**k)
        stop.set()
        return result
    tick('pilot',**(kw|dict(ingest_fn=collect,stop=stop)))
    assert calls==['cbu']
    assert len(references(dsn,clock=lambda:now[0])['rates'])==74


def test_retired_collector_never_ticks(monkeypatch):
    import kurs.collector as module
    monkeypatch.setenv('KURS_ALLOW_LIVE','1')
    monkeypatch.setenv('KURS_DELIVERY_MODE','disabled')
    monkeypatch.setattr(module.signal,'signal',lambda *_: None)
    monkeypatch.setattr('sys.argv',['collector','--pilot','outage','--sources','cbu','--max-seconds','1'])
    ticks=[]
    def unavailable(*a,**k):
        ticks.append(1)
        raise RuntimeError('database outage')
    monkeypatch.setattr(module,'tick',unavailable)
    import pytest
    with pytest.raises(SystemExit) as stopped:
        module.main()
    assert stopped.value.code == 2
    assert ticks == []
