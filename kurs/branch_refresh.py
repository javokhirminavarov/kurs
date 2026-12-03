"""Separate weekly Railway job. Does not touch rate policies or notifications."""
import json
import os
import ssl

import httpx

from .branch_directories import DIRECTORIES, parse_directory
from .db import connect, jb, require_schema
from .domain import digest, utcnow
from .ingest import save_body


def save_directory(conn, bank, url, body, retrieved_at, rows):
    body_hash = save_body(conn, body)
    for row in rows:
        row = dict(row)
        identity = row.pop('identity')
        branch_id = bank + ':' + identity
        payload = row | dict(public_distribution='official_directory',
                            location_review_status='source_published' if row['published_coordinates']['latitude'] is not None else 'coordinates_missing',
                            review_flags=[], provenance=dict(source_url=url, retrieved_at=retrieved_at.isoformat(),
                            body_hash=body_hash, extractor_version='official-branches-v1'))
        fingerprint = digest(payload)
        conn.execute('''INSERT INTO branches(id,bank_id,source_branch_id,identity_basis,city_id)
            VALUES (%s,%s,%s,%s,%s) ON CONFLICT(id) DO UPDATE SET city_id=EXCLUDED.city_id''',
            (branch_id, bank, row['source_branch_id'], 'source_id' if row['source_branch_id'] else 'derived_name_address', row['city_id']))
        revision = conn.execute('''INSERT INTO branch_revisions(branch_id,fingerprint,source_url,body_hash,retrieved_at,payload)
            VALUES (%s,%s,%s,%s,%s,%s) ON CONFLICT DO NOTHING RETURNING id''',
            (branch_id, fingerprint, url, body_hash, retrieved_at, jb(payload))).fetchone()
        if revision:
            conn.execute('UPDATE branches SET current_revision_id=%s WHERE id=%s', (revision['id'], branch_id))
    conn.execute('''INSERT INTO branch_refresh_attempts(bank_id,source_url,retrieved_at,status,record_count,body_hash)
        VALUES (%s,%s,%s,'success',%s,%s)''', (bank, url, retrieved_at, len(rows), body_hash))


def refresh(dsn=None, fetch=None):
    require_schema(dsn)
    results = []
    # One refresh at a time; each bank is committed independently.
    with connect(dsn) as lock:
        if not lock.execute('SELECT pg_try_advisory_lock(700008) AS ok').fetchone()['ok']:
            return [{'status': 'busy'}]
        try:
            with httpx.Client(timeout=40, follow_redirects=True, verify=ssl.create_default_context(),
                              headers={'User-Agent': 'KursXabar/1.0 (weekly official branch directory refresh)'}) as client:
                for bank, (url, parser, minimum) in DIRECTORIES.items():
                    at, body = utcnow(), None
                    try:
                        if fetch:
                            body = fetch(bank, url)
                        else:
                            response = client.get(url)
                            response.raise_for_status()
                            if len(response.content) > 12_000_000: raise ValueError('directory too large')
                            body = response.content
                        rows = parse_directory(parser, body)
                        with connect(dsn) as conn, conn.transaction():
                            old = conn.execute("SELECT record_count FROM branch_refresh_attempts WHERE bank_id=%s AND status='success' ORDER BY id DESC LIMIT 1", (bank,)).fetchone()
                            if len(rows) < minimum or (old and len(rows) < old['record_count'] * .6):
                                raise ValueError('empty or unexpectedly reduced directory; previous records retained')
                            save_directory(conn, bank, url, body, at, rows)
                        results.append(dict(bank=bank, status='success', records=len(rows)))
                    except Exception as exc:
                        # Failure never removes or rewrites a previous branch.
                        error = f'{type(exc).__name__}: {str(exc)[:250]}'
                        with connect(dsn) as conn:
                            body_hash = save_body(conn, body) if body else None
                            conn.execute('''INSERT INTO branch_refresh_attempts(bank_id,source_url,retrieved_at,status,error,body_hash)
                                VALUES (%s,%s,%s,'failed',%s,%s)''', (bank,url,at,error,body_hash))
                        results.append(dict(bank=bank,status='failed',error=error))
        finally:
            lock.execute('SELECT pg_advisory_unlock(700008)')
    return results


def main():
    if not os.getenv('RAILWAY_ENVIRONMENT_ID'):
        raise SystemExit('Branch refresh runtime belongs on Railway.')
    from .branch_bootstrap import bootstrap
    require_schema()
    print(json.dumps({'official_baseline_imported': bootstrap()}), flush=True)
    result = refresh()
    print(json.dumps(result, ensure_ascii=False))
    if any(r['status'] == 'failed' for r in result): raise SystemExit(1)


if __name__ == '__main__':
    main()
