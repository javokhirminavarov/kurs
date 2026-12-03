"""Bounded public HTTP evidence capture, never an application worker."""
import concurrent.futures
import hashlib
import json
import ssl
from datetime import datetime, timezone
from pathlib import Path

import httpx
from bs4 import BeautifulSoup

ROOT = Path(__file__).resolve().parent
OUT = ROOT / 'evidence' / 'daily-review'


def capture(item):
    key, url = item
    OUT.mkdir(exist_ok=True, parents=True)
    meta = dict(url=url, started_at=datetime.now(timezone.utc).isoformat())
    try:
        r = httpx.get(url, verify=ssl.create_default_context(), follow_redirects=True,
                      timeout=25, headers={'User-Agent': 'KursXabar/1.0 (daily public rate check)'})
        meta.update(status=r.status_code, final_url=str(r.url), sha256=hashlib.sha256(r.content).hexdigest())
        (OUT / f'{key}.body').write_bytes(r.content)
        soup = BeautifulSoup(r.content, 'html.parser')
        (OUT / f'{key}.txt').write_text(soup.get_text(' ', strip=True), encoding='utf-8')
    except Exception as exc:
        meta['error'] = str(exc)
    meta['retrieved_at'] = datetime.now(timezone.utc).isoformat()
    (OUT / f'{key}.json').write_text(json.dumps(meta, indent=2), encoding='utf-8')
    return key, meta


if __name__ == '__main__':
    import sys
    targets = json.loads(Path(sys.argv[1]).read_text('utf-8'))
    with concurrent.futures.ThreadPoolExecutor(max_workers=6) as pool:
        for key, meta in pool.map(capture, targets.items()):
            print(key, meta.get('status'), meta.get('error', ''), flush=True)
