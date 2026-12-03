from pathlib import Path
from datetime import datetime, timezone

import pytest
from fastapi.testclient import TestClient

from kurs.api import create_app
from kurs.branch_directories import DIRECTORIES, coordinates, city_name, deduplicate, record, parse_directory
from kurs.branch_refresh import refresh, save_directory
from kurs.db import connect

EVIDENCE = Path(__file__).resolve().parents[1] / 'research/evidence/branch-map'


def captured(bank, _url=None):
    key = bank + '-feed' if bank in ('cbu-87', 'cbu-77') else bank
    return (EVIDENCE / (key + '.body')).read_bytes()


@pytest.mark.parametrize('bank,count,mapped,fx', [
    ('cbu-69',90,90,90), ('cbu-75',34,0,34), ('cbu-81',25,25,0),
    ('cbu-74',85,85,0), ('cbu-87',19,19,0), ('cbu-77',64,64,62), ('cbu-10',17,0,0), ('cbu-5',2,0,2),
])
def test_official_directory_replay(bank, count, mapped, fx):
    rows = parse_directory(DIRECTORIES[bank][1], captured(bank))
    assert len(rows) == count
    assert sum(r['published_coordinates']['latitude'] is not None for r in rows) == mapped
    assert sum(r['fx_service_evidence']['published'] is True for r in rows) == fx
    assert all(r['branch_type'] != 'atm' for r in rows)
    assert len({r['identity'] for r in rows}) == len(rows)


def test_coordinate_order_missing_values_and_deduplication():
    for pair in [(69,41), (0,0), (float('nan'),69), (None,69), (41,180)]:
        assert coordinates(*pair) == {'latitude':None,'longitude':None}
    assert coordinates('41.31','69.28')['latitude'] == 41.31
    one = record('Synthetic office', 'Synthetic address', id='synthetic-1')
    same = record('SYNTHETIC OFFICE', 'Synthetic address', id='synthetic-2')
    atm = record('Bankomat №24', 'Synthetic address', id='synthetic-atm')
    assert len(deduplicate([one,same,atm])) == 1
    assert city_name('Ташкент') == city_name('Tashkent') == 'Toshkent'
    assert city_name(None, 'Navoiy ko‘chasi 3') is None
    assert city_name(None, 'Toshkent shahri, Navoiy ko‘chasi 3') == 'Toshkent'
    assert city_name('Toshkent sh, Sergeli tumani') == 'Toshkent'
    assert city_name('Samarqand viloyati', 'Samarqand sh., 3-uy') == 'Samarqand'
    assert city_name('Toshkent viloyati', 'Chirchiq sh., 4-uy') == 'Chirchiq'


def test_public_filters_and_failed_refresh_preserves_records(dsn):
    result = refresh(dsn, fetch=captured)
    assert all(r['status'] == 'success' for r in result)
    client = TestClient(create_app(dsn))
    all_rows = client.get('/branches').json()['records']
    assert len(all_rows) == 336
    selected = client.get('/branches?city=Tashkent&bank=cbu-69').json()['records']
    assert len(selected) == 28
    assert all(r['city_id']=='Toshkent' and r['bank_id']=='cbu-69' for r in selected)
    assert all(set(r['provenance']) == {'source_url','retrieved_at'} for r in all_rows)
    assert client.get('/branches?city=missing&bank=cbu-69').json()['records'] == []
    failed = refresh(dsn, fetch=lambda *_: b'[]')
    assert all(r['status'] == 'failed' for r in failed)
    assert client.get('/branches').json()['records'] == all_rows
    with connect(dsn) as conn:
        assert conn.execute("SELECT count(*) AS n FROM branch_refresh_attempts WHERE status='failed'").fetchone()['n'] == 8


def test_same_capture_stable_identity_and_revision(dsn):
    bank = 'cbu-69'
    url, parser, _ = DIRECTORIES[bank]
    body = captured(bank)
    rows = parse_directory(parser, body)
    at = datetime(2026,12,3,tzinfo=timezone.utc)
    with connect(dsn) as conn:
        save_directory(conn, bank, url, body, at, rows)
        save_directory(conn, bank, url, body, at, rows)
        assert conn.execute('SELECT count(*) AS n FROM branches').fetchone()['n'] == 90
        assert conn.execute('SELECT count(*) AS n FROM branch_revisions').fetchone()['n'] == 90


def test_official_baseline_is_idempotent_and_keeps_original_retrieval_time(dsn):
    import json
    from kurs.branch_bootstrap import bootstrap
    assert bootstrap(dsn) == 90
    assert bootstrap(dsn) == 0
    expected = json.loads((EVIDENCE/'cbu-69.meta.json').read_text('utf-8'))['retrieved_at']
    rows = TestClient(create_app(dsn)).get('/branches?bank=cbu-69').json()['records']
    assert len(rows) == 90
    assert all(r['provenance']['retrieved_at'] == expected for r in rows)
