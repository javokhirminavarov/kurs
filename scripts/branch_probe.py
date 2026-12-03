"""Bounded official-directory research; HTTP reads only, no application runtime."""
import concurrent.futures
import hashlib
import json
import re
import sys
import ssl
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import urljoin

import httpx

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / 'research/evidence/branch-map'


def capture(item):
    bank, url = item
    target = OUT / bank
    if target.with_suffix('.body').exists():
        return bank, 'already captured'
    meta = dict(bank_id=bank, url=url, retrieved_at=datetime.now(timezone.utc).isoformat())
    try:
        r = httpx.get(url, verify=ssl.create_default_context(), timeout=35, follow_redirects=True, headers={'User-Agent': 'KursXabar/1.0 (official branch directory research)'})
        meta.update(status=r.status_code, final_url=str(r.url), sha256=hashlib.sha256(r.content).hexdigest(), bytes=len(r.content))
        target.with_suffix('.body').write_bytes(r.content)
        return bank, r.status_code, len(r.content)
    except Exception as e:
        meta['error'] = type(e).__name__
        return bank, meta['error']
    finally:
        target.with_suffix('.meta.json').write_text(json.dumps(meta, indent=2), 'utf-8')


if __name__ == '__main__':
    sys.stdout.reconfigure(encoding='utf-8')
    OUT.mkdir(exist_ok=True)
    catalog = json.loads((ROOT/'kurs/bank_catalog.json').read_text('utf-8'))
    survey = {r['bank_id']: r for r in json.loads((ROOT/'research/homepage-survey.json').read_text('utf-8'))}
    overrides = {
        'cbu-69': 'https://kapitalbank.uz/branches?tab=branch',
        'cbu-81': json.loads((ROOT/'research/branch-api-targets.json').read_text('utf-8'))['branches-81-json'],
        'cbu-75': 'https://www.infinbank.com/uz/private/exchange_offices/',
        'cbu-44': 'https://trustbank.uz/uz/branches/',
        'cbu-64': 'https://hamkorbank.uz/filials/',
        'cbu-5': 'https://www.kdb.uz/uz/individuals/exchange-office',
        'cbu-87': 'https://www.anorbank.uz/about/contacts/',
    }
    inventory = []
    for b in catalog.values():
        s = survey[b['bank_id']]
        links = s.get('discovery', {}).get('links', [])
        link = next((x['href'] for x in links if re.search(r'filial|ofis|branch|tarmog|office', x['text'], re.I)), None)
        url = overrides.get(b['bank_id']) or (urljoin(s['website'], link) if link else None)
        inventory.append(dict(bank_id=b['bank_id'], name=b['name'], directory_url=url,
                              status='discovered' if url else 'directory_not_yet_resolved'))
    (OUT/'inventory.json').write_text(json.dumps(inventory, ensure_ascii=False, indent=2), 'utf-8')
    with concurrent.futures.ThreadPoolExecutor(max_workers=4) as pool:
        for result in pool.map(capture, [(b['bank_id'], b['directory_url']) for b in inventory if b['directory_url']]):
            print(result, flush=True)
