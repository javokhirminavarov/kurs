"""Build reviewable inventory from CBU capture plus manually reviewed source findings.

Currency lists describe visible positive buy AND sell values unless a side is overridden.
They are observations, not a promise of executable service or complete supported currencies.
"""
import json
from pathlib import Path
from fetch import ROOT

# licence: (short name, evidence key, status, currencies with two positive sides, findings)
NOTES={
22:('NBU','rates-22','html_candidate','USD EUR GBP CHF CNY JPY RUB KZT','Office/Milliy/legal-entity sections; select office rates. Effective date 01.12.2026. No branch quote verified.'),
25:('Xalq Bank','rates-25','dynamic_unresolved','','Static page exposes headings/placeholders; no usable prices captured. Do not ingest displayed converter zero.'),
53:('Asakabank','cbu-53','dynamic_unresolved','','HTTP 200 contains app markup/scripts but no readable rate values. Dedicated rate URL/feed unresolved.'),
17:('SQB','rates-17','product_page_only','','Official page describes office/ATM/mobile exchange and lists USD EUR GBP CHF RUB JPY as services; no numeric table captured.'),
78:('Agrobank','rates-78','dynamic_unresolved','','Direct HTML shell lacks rates. Search-rendered official English page showed USD/EUR/GBP/JPY/CHF two-sided and RUB sell-only, dated 14.10.2026; not accepted as a current direct capture.'),
77:('BRB','rates-77','dynamic_unresolved','','Rate table headers and individual/legal-entity selector only; prices require further client-data investigation.'),
8:('Turonbank','rates-8','future_dated_hold','USD EUR GBP JPY CHF RUB KZT','Office/mobile/ATM tables accessible at canonical non-www host. Office effective time 02.12.2026 09:00 is in the future at capture; exclude until effective time clarified.'),
37:('Mikrokreditbank','rates-37','geography_review','USD EUR GBP CHF JPY','RUB buy blank, sell 147. Separate regional USD table differs from generic table; cannot flatten into one national quote.'),
48:('Aloqabank','rates-48','geography_review','USD EUR GBP JPY CHF RUB','Separate regional KXKM USD table; Navoiy differs from other offices. Requires geographic applicability model.'),
83:('AVO bank','cbu-83','no_rate_source_found','','Homepage inspected; no comparable public office-rate table located. Does not prove absence of FX service.'),
82:('Madad Invest Bank','rates-82','html_candidate','USD EUR RUB','Main exchange table plus separate ATM table. GBR (as published) and JPY are zero; never correct GBR to GBP or ingest zero without bank clarification.'),
71:('ABB Davr Bank','rates-71','stale_hold','USD CHF GBP EUR','Bank-office date 23 November 2026; RUB all zero, JPY buy zero/sell positive. Mobile and corporate tables separate. Use current CBU name, preserve source spelling.'),
81:('Orient Finans','rates-81','pilot_probed','USD EUR GBP CHF JPY RUB','Office rates selected; explicit 1-unit labels; date 01.12.2026. Homepage has distinct app/business/ATM rates. Site displays test-mode notice. RUB/JPY wide-spread review.'),
84:('Poytaxt Bank','rates-84','geography_review','USD EUR GBP JPY CHF RUB','Tashkent table distinct from Bukhara/Fergana USD tables, plus mobile/ATM. Rate time 01.12.2026 12:45:00 without offset.'),
96:('Tayanch mikromoliya banki','rates-96','html_candidate','USD EUR','Listed in CBU commercial-bank directory; include in universe. Effective 01/12/2026 09:00. Office/app meaning needs confirmation.'),
10:('Ipak Yuli','rates-10','partial_html','USD','USD quote in header. Product text explicitly describes buying/selling USD EUR RUB; EUR/RUB numerical quotes not captured. Exchange-office directory table includes identifiers, addresses and phones.'),
68:('Universalbank','rates-68','dynamic_unresolved','','Direct response inspected; branch-aware currency interface requires client data. Search-rendered official page shows head-office USD/EUR/JPY/GBP two-sided, RUB buy zero; regional differences disclosed. Not treated as directly captured quotes.'),
89:('Open bank','cbu-89','no_rate_source_found','','Homepage and official search inspected; comparable exchange-office quote source not identified. Transfer conversion is a different product.'),
90:('APEX BANK','rates-90','html_candidate','USD EUR RUB','HTML rate table with date 01.12.2026 and directional change indicators. Parser must isolate rate values from change amounts; product/nominal confirmation pending.'),
44:('Trastbank','rates-44','html_candidate','USD EUR GBP JPY CHF RUB CNY','HTML table, buy/sell time 01.12.2026 09:00; separate office table exists but USD cells were empty. Do not treat generic rate as verified office-specific rate.'),
70:('Octobank','rates-70','html_candidate','USD EUR GBP JPY RUB CHF','Dedicated branch-rate page, dated 01.12.2026. Mobile/ATM links are separate; good next adapter candidate.'),
69:('Kapitalbank','rates-69','pilot_probed','USD EUR RUB GBP CHF JPY KZT','Public Nuxt JSON embedded in HTML; physicalClients.bankRate matched against visible branch table. lastUpdate has no offset. CNY sides null; scale is not nominal.'),
79:('Asia Alliance Bank','rates-79','html_candidate','USD EUR RUB GBP CHF JPY','Exchange-office rates accessible; ATM/app separate. Date 01.12.2026. Office and branch-detail directory links available.'),
42:('Garant bank','rates-42','html_candidate','USD EUR GBP RUB CHF JPY','Registry www host timed out; canonical official rate page succeeded. Cash/app/ATM sections. Quote date 01.12.2026; generic page date 2023 and CBU widget mismatch must not be used as quote time/reference.'),
87:('ANOR BANK','rates-87','geography_review','USD EUR RUB GBP KZT','Office USD region rows, ATM and amount-tiered app USD quotes separate. CHF/JPY sell zero. GBP buy 1490 vs sell 16350 is suspicious; preserve and quarantine.'),
86:('TBC Bank','rates-86','product_review','USD EUR','USD/EUR two-sided; RUB/GBP/AUD rows only CBU values. Page contains 28.11.2026 table time and 30.11.2026 calculator time. Office applicability not established; no office ranking.'),
88:('UZUM BANK','cbu-88','dynamic_unresolved','','Direct homepage loading shell. Official tariffs discuss app/card conversion; no verified public exchange-office offer source. Partner transfer API is not an authorized office quote feed.'),
91:('HAYOT BANK','rates-91','dynamic_unresolved','','Official individual-rate route found; direct page is client-rendered shell. Currency/value support not verified.'),
75:('Invest Finance Bank','rates-75','pilot_probed','USD EUR GBP RUB JPY CHF','Explicit exchange-office rows separate from app/ATM. No rate timestamp on this page. One-unit convention inferred, not an explicit nominal field. RUB/JPY wide-spread review.'),
64:('Hamkorbank','rates-64','dynamic_unresolved','','Official rate and exchange-office pages inspectable; USD EUR RUB JPY CHF GBP labels but numeric values absent in direct response. Branch names/hours appear in search-rendered page; no machine feed verified.'),
5:('KDB Bank Uzbekistan','rates-5','html_candidate','USD EUR','UZS office quote table has RUB n/a/n/a. Other tables include ATM, legal-entity, reference and cross-rates; must remain separate. Page-update date is not necessarily quote timestamp.'),
1:('Ziraat Bank Uzbekistan','rates-1','dynamic_unresolved','','CBU-listed utbk.com is a coming-soon page. Official ziraatbank.uz rate page found by primary-source search; direct table has headers only. Search-rendered USD/EUR/TRY values not accepted as captured quotes; reconcile registry website.'),
95:('SODEROT / Saderat','cbu-95','stale_hold','USD EUR','CBU name is SODEROT; website calls bank Saderat. Homepage rate date 07.07.2026. Registry licence date 08.01.1900 is anomalous; preserve, do not correct.'),
85:('Tenge Bank','rates-85','dynamic_unresolved','','Direct page has individual/legal-entity/ATM/Tenge24 selectors but no numeric quotes. Page-level update 05.11.2026 17:18; not verified as rate time.')}
NOTES[74]=('Ipoteka-bank','rates-74','html_candidate','USD EUR GBP JPY CHF','Branch table plus separate ATM and mobile tables. RUB not in captured branch table. Homepage reports update time but dedicated table timestamp association needs review; do not substitute mobile USD/EUR prices.')

def build():
    rows=json.loads((ROOT/'registry.json').read_text(encoding='utf-8'))
    registry_meta=json.loads((ROOT/'evidence/discovery/cbu-registry.meta.json').read_text())
    out=[]
    for row in rows:
        n=int(row['bank_id'].split('-')[1]); name,key,status,currencies,notes=NOTES[n]
        m=json.loads((ROOT/f'evidence/discovery/{key}.meta.json').read_text())
        txt=(ROOT/f'evidence/discovery/{key}.text.txt').read_text(encoding='utf-8')
        has_attribution=any(x in txt.lower() for x in ['manba koʻrsatilishi shart','havola majburiy','havola ko','saytini ko','ссылка на','asl manbai'])
        sides={c:{'buy':'positive_observed','sell':'positive_observed'} for c in currencies.split()}
        if n==37: sides['RUB']={'buy':'missing','sell':'positive_observed'}
        if n==71:
            sides['RUB']={'buy':'zero_invalid','sell':'zero_invalid'}
            sides['JPY']={'buy':'zero_invalid','sell':'positive_observed'}
        if n==69: sides['CNY']={'buy':'null','sell':'null'}
        if n==82:
            for c in ['GBR','JPY']: sides[c]={'buy':'zero_invalid','sell':'zero_invalid'}
        if n==87:
            for c in ['JPY','CHF']: sides[c]={'buy':'positive_observed','sell':'zero_invalid'}
        if n==5: sides['RUB']={'buy':'n/a','sell':'n/a'}
        row.update(short_name=name,registry_url=registry_meta['url'],registry_capture=registry_meta['retrieved_at'],
            rate_source_url=m['url'] if key.startswith('rates') or n==95 else None,
            inspected_url=m['url'],resolved_url=m.get('final_url'),inspection_at=m['retrieved_at'],
            http_status=m.get('status'),page_inspected=m.get('status')==200,
            numeric_rate_source_inspected=bool(sides),observed_currency_sides=sides or None,
            feasibility_status=status,findings=notes,
            format='HTML with embedded public Nuxt JSON' if n==69 else 'HTML (may require client data)',
            collection_method='source-specific HTTP GET and strict parse; pilot only implemented for 69/75/81',
            documented_api=None,redistribution_permission='unknown',
            attribution='source link required by inspected page/footer' if has_attribution else 'unknown; attribution recommended',
            terms_scope='Public access and attribution notice do not establish automated commercial redistribution rights.',
            nominal='explicit 1' if n==81 else 'unknown/not verified in inventory',quote_currency='UZS' if sides else None,
            source_timezone='unknown unless separately documented',rate_limit='not published in inspected material',
            evidence_file=f'evidence/discovery/{key}.body',evidence_metadata=f'evidence/discovery/{key}.meta.json')
        out.append(row)
    assert len(out)==35 and len({r['bank_id'] for r in out})==35
    (ROOT/'source-inventory.json').write_text(json.dumps(out,ensure_ascii=False,indent=2),encoding='utf-8')
    lines=['# Official source inventory — 1 December 2026','',
        'Verified universe: 35 entries in the [CBU Uzbek head-office registry](https://cbu.uz/uz/credit-organizations/banks/head-offices/), page marked updated 27 November 2026. Exact legal names, licence strings, timestamps, redirects and evidence paths are in [source-inventory.json](source-inventory.json). `cbu-N` is a Kurs research identifier derived from licence N, not an official API identifier. The downloaded spreadsheet was dated 3 September; the live registry is the baseline. No competitor data supplies this inventory.','',
        'Every listed homepage was attempted. HTTP 200 alone does not mean a usable rate source. Blank currency coverage means unknown, not unsupported. Values below describe captured pages only; search-rendered observations are explicitly qualified in notes. Dates are UTC capture dates; local timezone is UTC+5.','',
        '| Licence / bank | Official website (CBU) | Rate source / inspected page | Positive buy & sell currencies | Status / evidence |',
        '|---|---|---|---|---|']
    for r in out:
        cs=' '.join(c for c,v in (r['observed_currency_sides'] or {}).items() if set(v.values())=={'positive_observed'}) or 'Unknown'
        url=r['rate_source_url'] or r['inspected_url']
        lines.append(f"| {r['license_raw'].split(',')[0]} — {r['short_name']} | [website]({r['website']}) | [source]({url}) | {cs} | {r['feasibility_status']}: {r['findings']} [capture]({r['evidence_metadata']}) |")
    lines += ['', '## Interpretation and limits','',
        '- Inventory candidates are not approved production coverage. Unknown redistribution terms apply to all banks until clarified; a footer requiring a source link is evidence of attribution obligations, not a blanket data licence.',
        '- Three pilots have repeated technical collection evidence; other accessible tables received one discovery inspection. See [feasibility findings](FEASIBILITY.md) for their stronger evidence and restrictions.',
        '- RUB is one-sided at Mikrokreditbank; absent at KDB; zero-filled at ABB Davr. ANOR has zero sell values for CHF/JPY and a suspicious GBP spread. Preserve each side separately.',
        '- Turon is future-dated; ABB Davr and Saderat show old quote dates. Successful retrieval never resets a known old/future effective date.',
        '- Aloqa, Mikrokredit, Poytaxt and ANOR expose geographic variation. Universal discloses regional variation in its search-rendered official page. They need geographic adapters before joining a bank-level comparison.',
        '- CBU licence dates include apparent 1900 placeholders (including HAYOT and SODEROT); preserve raw strings. CBU and Infin footer licence dates differ. Registry utbk.com is parked; reconcile Ziraat’s current site before onboarding. These are evidence-quality issues, not inferred licence revocations.',
        '- Dedicated sources were not located for AVO, Open bank, Uzum and Asaka during this inspection. Do not invent API endpoints or assume that these banks do not offer FX.',
        '- No authentication, anti-bot bypass, paid feeds or bank/customer credentials were used. No published source rate limits were found in inspected material.']
    (ROOT/'SOURCE_INVENTORY.md').write_text('\n'.join(lines)+'\n',encoding='utf-8')
    print('Wrote',len(out),'bank records')
if __name__=='__main__': build()
