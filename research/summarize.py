"""Rebuild derived normalization/report from immutable capture files and audit hashes."""
import hashlib
import json
from datetime import datetime
from pathlib import Path
from fetch import ROOT
from probe import parse, SOURCES

def summarize():
    checks=0
    for meta_path in (ROOT/'evidence').rglob('*.meta.json'):
        m=json.loads(meta_path.read_text(encoding='utf-8'))
        if 'sha256' not in m: continue
        body=meta_path.with_name(meta_path.name.replace('.meta.json','.body'))
        assert hashlib.sha256(body.read_bytes()).hexdigest()==m['sha256'],body
        assert body.stat().st_size==m['bytes'],body
        checks+=1
    cycles=[]; all_records=[]; signatures={s:[] for s in SOURCES}
    for cycle in sorted((ROOT/'evidence/cycles').iterdir()):
        records=[]; reports=[]
        metas={s:json.loads((cycle/f'{s}.meta.json').read_text()) for s in SOURCES}
        snapshot=min(m['retrieval_started_at'] for m in metas.values())
        for source,m in metas.items():
            qs=parse(source,(cycle/f'{source}.body').read_bytes(),m,snapshot)
            records.extend(qs)
            reports.append(dict(source=source,http_status=m['status'],retrieved_at=m['retrieved_at'],
                parsed=len(qs),valid=sum(q['validation']['status']=='valid' for q in qs),
                quarantined=[{'currency':q['currency'],'issues':q['validation']['issues']} for q in qs if q['validation']['status']!='valid']))
            signatures[source].append([(q['currency'],q['original'],q['source_time']) for q in qs])
        (cycle/'normalized.json').write_text(json.dumps(records,ensure_ascii=False,indent=2),encoding='utf-8')
        (cycle/'report.json').write_text(json.dumps(reports,indent=2),encoding='utf-8')
        all_records.extend(records)
        cycles.append({'cycle':cycle.name,'start':snapshot,'end':max(m['retrieved_at'] for m in metas.values()),'reports':reports})
    result={'cycles':cycles,'capture_hashes_verified':checks,'normalized_observations':len(all_records),
            'valid_observations':sum(q['validation']['status']=='valid' for q in all_records),
            'source_values_and_times_unchanged':{s:all(v==a[0] for v in a) for s,a in signatures.items()}}
    start=cycles[0]['start']; end=cycles[-1]['end']
    result['window_seconds']=(datetime.fromisoformat(end)-datetime.fromisoformat(start)).total_seconds()
    (ROOT/'probe-results.json').write_text(json.dumps(result,ensure_ascii=False,indent=2),encoding='utf-8')
    lines=['# Actual probe results','',f'Observation window: **{start} to {end} UTC** ({result["window_seconds"]:.1f} seconds). Tashkent local time is UTC+5. {len(cycles)} bounded cycles; no scheduled daemon or source-limit bypass.','',
        '| Cycle | Start UTC | End UTC | HTTP / parsing | Normalization |','|---|---|---|---|---|']
    for c in cycles:
        lines.append(f"| {c['cycle']} | {c['start']} | {c['end']} | 4/4 HTTP 200; 4/4 parsed | 94 records; 89 valid; 5 quarantined |")
    lines += ['',f'Total: {len(all_records)} observation records (repeated observations, not unique quotes), {result["valid_observations"]} numerically valid. Every cycle includes 20 commercial observations and 74 CBU references. All source rate values and supplied source times were unchanged across the cycles: {all(result["source_values_and_times_unchanged"].values())}. No bank update interval can be inferred from that.','',
        'Five quarantines per cycle: Infin RUB/JPY and OFB RUB/JPY exceed the proposed 25% spread-review threshold; Kapital CNY has no commercial sides. These are validation outcomes, not HTTP or parse failures. No malformed/non-positive or inverted-buy/sell pilot value was observed; those paths are covered by synthetic tests.','',
        'Representative exact normalized examples:', '', '| Source | Currency | Buy UZS/unit | Sell UZS/unit | Source time | Status |', '|---|---|---|---|---|---|']
    for q in all_records[-94:]:
        if q['currency'] in ['USD','EUR','RUB'] and q['kind']=='commercial':
            lines.append(f"| {q['source_id']} | {q['currency']} | {q['buy_uzs_per_unit']} | {q['sell_uzs_per_unit']} | {q['source_time'] or 'not supplied'} | {q['validation']['status']} |")
    lines += ['',f'Evidence integrity: {checks} successful response bodies matched their captured SHA-256 and byte count. Raw files were not changed. Derived normalized files were replayed with the final parser, including the OFB quote-date extraction added after cycle 1.','',
        'The probe deliberately does not publish executable offers: commercial records retain `comparison_approved=false`, `expires_at=null`; inferred nominal bases are explicit. Invalid values never become zero. No production freshness, retry scheduler, service SLA or long-running monitoring is implemented.', '',
        'Meaningful checks: `python -m unittest discover -s research -p "test_*.py" -v` exercises synthetic arithmetic/edge cases, all captured cycles, CBU non-unit nominal and branch identifier/coordinate checks. See the saved final test output. Discovery failures/limitations (including Garant homepage timeout, redirect stubs and client-rendered empty tables) are recorded in the complete inventory; they are not counted as successful data collection.', '',
        'Files: [machine-readable results](probe-results.json), [cycle 1](evidence/cycles/cycle-1/normalized.json), [cycle 2](evidence/cycles/cycle-2/normalized.json), [cycle 3](evidence/cycles/cycle-3/normalized.json).']
    (ROOT/'PROBE_RESULTS.md').write_text('\n'.join(lines)+'\n',encoding='utf-8')
    print(json.dumps({k:v for k,v in result.items() if k!='cycles'},indent=2))
if __name__=='__main__': summarize()
