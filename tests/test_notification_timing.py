from datetime import datetime, timedelta, timezone

from kurs.evaluation import collection_boundary, publication_ready, comparison

AT = datetime(2026, 12, 4, 4, tzinfo=timezone.utc)


def test_daily_publication_boundary_and_future_rejection():
    yesterday = {'created_at': (AT-timedelta(days=1)+timedelta(minutes=5)).isoformat()}
    assert collection_boundary(AT-timedelta(seconds=1)) == AT-timedelta(days=1)
    assert publication_ready(yesterday, AT-timedelta(seconds=1), 'public')
    assert not publication_ready(yesterday, AT, 'public')
    today = {'created_at': (AT+timedelta(minutes=8)).isoformat()}
    assert not publication_ready(today, AT, 'public')
    assert publication_ready(today, AT+timedelta(minutes=8), 'public')


def test_notification_freshness_separate_from_quote_grace(monkeypatch):
    seen = []
    monkeypatch.setattr('kurs.evaluation.calculate', lambda observations, *a, **kw: seen.extend(observations))
    old = {'source_id':'a','retrieved_at':(AT-timedelta(days=1)+timedelta(minutes=5)).isoformat(),
           'expires_at':(AT+timedelta(minutes=30)).isoformat()}
    fresh = old | {'retrieved_at':AT.isoformat()}
    snap = {'id':'s','observations':[old,fresh], 'source_policies':{'a':{'freshness_schedule':'daily_0900_tashkent'}}}
    comparison(snap,'USD','Sotaman',AT,'public')
    assert seen == [fresh]
