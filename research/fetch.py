"""Small public-source evidence capture utility; no credentials or bypasses."""
import argparse
import hashlib
import json
import re
from datetime import datetime, timezone
from pathlib import Path
from urllib.request import Request, urlopen
from urllib.error import HTTPError

ROOT = Path(__file__).resolve().parent

def capture(key, url, folder="discovery"):
    if not re.fullmatch(r'[a-zA-Z0-9_-]+', key): raise ValueError('invalid evidence key')
    if not re.fullmatch(r'[a-zA-Z0-9_/-]+', folder) or '..' in folder:
        raise ValueError('invalid evidence folder')
    started = datetime.now(timezone.utc).isoformat()
    target = ROOT / "evidence" / folder
    target.mkdir(parents=True, exist_ok=True)
    if (target/f'{key}.meta.json').exists(): raise ValueError('capture already exists')
    meta = {"key": key, "url": url, "retrieval_started_at": started}
    try:
        request = Request(url, headers={"User-Agent": "KursFeasibility/0.1 (public source research)", "Accept": "text/html,application/json,text/plain"})
        with urlopen(request, timeout=25) as response:
            body = response.read(8_000_001)
            if len(body)>8_000_000: raise ValueError('response exceeds capture limit')
            meta.update(status=response.status, final_url=response.url,
                        content_type=response.headers.get("Content-Type"),
                        http_date=response.headers.get("Date"),
                        last_modified=response.headers.get("Last-Modified"),
                        retry_after=response.headers.get("Retry-After"))
        meta["sha256"] = hashlib.sha256(body).hexdigest()
        meta["bytes"] = len(body)
        (target / f"{key}.body").write_bytes(body)
    except Exception as exc:
        meta.update(error=str(exc), status=getattr(exc, "code", None))
    meta["retrieved_at"] = datetime.now(timezone.utc).isoformat()
    (target / f"{key}.meta.json").write_text(json.dumps(meta, indent=2, ensure_ascii=False), encoding="utf-8")
    return meta

if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("key")
    p.add_argument("url")
    p.add_argument("--folder", default="discovery")
    a = p.parse_args()
    print(json.dumps(capture(a.key, a.url, a.folder), ensure_ascii=False))
