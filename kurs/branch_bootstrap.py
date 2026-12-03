"""Import the checked official Kapital response when no public baseline exists.

This is real source evidence, not synthetic test/demo data. Keep its original
retrieval time; a later unsuccessful HTTP refresh must never make it look fresh.
"""
import hashlib
import json
from datetime import datetime
from pathlib import Path

from .branch_directories import DIRECTORIES, parse_directory
from .branch_refresh import save_directory
from .db import connect

EVIDENCE = Path(__file__).resolve().parents[1] / 'research/evidence/branch-map'


def bootstrap(dsn=None):
    bank = 'cbu-69'
    url, parser, minimum = DIRECTORIES[bank]
    with connect(dsn) as conn, conn.transaction():
        conn.execute('SELECT pg_advisory_xact_lock(700008)')
        existing = conn.execute("""SELECT count(*) AS n FROM branches b
            JOIN branch_revisions r ON r.id=b.current_revision_id
            WHERE bank_id=%s AND r.payload->>'public_distribution'='official_directory'""", (bank,)).fetchone()['n']
        if existing:
            return 0
        body = (EVIDENCE / 'cbu-69.body').read_bytes()
        meta = json.loads((EVIDENCE / 'cbu-69.meta.json').read_text('utf-8'))
        if meta['url'] != url or meta['status'] != 200 or hashlib.sha256(body).hexdigest() != meta['sha256'] or len(body) != meta['bytes']:
            raise ValueError('official baseline integrity mismatch')
        rows = parse_directory(parser, body)
        if len(rows) < minimum:
            raise ValueError('official baseline unexpectedly empty')
        save_directory(conn, bank, url, body, datetime.fromisoformat(meta['retrieved_at']), rows)
        return len(rows)
