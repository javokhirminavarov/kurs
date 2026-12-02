"""Snapshot test-only account tables before/after a project PostgreSQL restart."""
import hashlib
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from kurs.db import connect

root = Path(__file__).resolve().parents[1]
dsn = 'postgresql://kurs:kurs_local@127.0.0.1:56432/kurs_auth_browser_test'
result = {}
with connect(dsn) as conn:
    for table in ['users', 'notification_preferences', 'alert_rules', 'rule_save_receipts']:
        # Fixed table names, no CLI SQL identifiers; only counts/digests leave process memory.
        rows = conn.execute(f'SELECT * FROM {table}').fetchall()
        canonical = sorted(json.dumps(r, sort_keys=True, default=str) for r in rows)
        result[table] = {'count': len(rows), 'sha256': hashlib.sha256('\n'.join(canonical).encode()).hexdigest()}
if sys.argv[1] == 'before':
    if not result['alert_rules']['count']:
        raise SystemExit('Run account browser tests first; durable rules must exist')
    (root / '.local/auth-restart-before.json').write_text(json.dumps(result))
elif sys.argv[1] == 'after':
    previous = json.loads((root / '.local/auth-restart-before.json').read_text())
    assert result == previous, 'Account data changed across PostgreSQL restart'
    (root / 'verification/auth-postgres-restart.json').write_text(json.dumps({'equal': True, 'tables': result}, indent=2))
    print('PostgreSQL restart preserved all user/preferences/rules/receipt rows exactly.')
else:
    raise SystemExit('Use before or after')
