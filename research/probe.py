"""One bounded collection cycle; run again later, not a polling daemon."""
import argparse
import json
import re
from datetime import datetime, timezone
from decimal import Decimal
from bs4 import BeautifulSoup
from fetch import ROOT, capture
from normalize import normalize

SOURCES={
 'infinbank':('cbu-75','https://www.infinbank.com/uz/private/exchange-rates/'),
 'ofb':('cbu-81','https://ofb.uz/kursy-valyut'),
 'kapitalbank':('cbu-69','https://kapitalbank.uz/personal/exchange-rate'),
 'cbu':(None,'https://cbu.uz/uz/arkhiv-kursov-valyut/json/')}

def nuxt_values(soup):
    return json.loads(soup.select_one('#__NUXT_DATA__').string,parse_float=Decimal)

def parse(source, body, meta, snapshot):
    bank,url=SOURCES[source]
    base=dict(bank_id=bank,source_id=source,source_url=url,retrieved_at=meta['retrieved_at'],
              definition='retail_exchange_office',applicability='bank_publication',
              nominal='1',original_nominal=None,nominal_basis='unit_one_inferred_pending_bank_confirmation',
              snapshot_id=snapshot)
    records=[]
    if source=='cbu':
        for row in json.loads(body,parse_float=Decimal):
            args=base|dict(currency=row['Ccy'],buy=None,sell=None,nominal=row.get('Nominal'),
                 original_nominal=row.get('Nominal'),nominal_basis='source_explicit',reference=row.get('Rate'),
                 kind='reference',definition='cbu_official_reference',applicability='UZ',
                 source_time=row.get('Date'),source_time_precision='effective_date',source_timezone=None)
            records.append(normalize(**args))
        return records
    soup=BeautifulSoup(body,'html.parser',from_encoding='utf-8')
    if source=='infinbank':
        tables=[t for t in soup.select('table') if 'Ayrboshlash shoxobchasi' in t.get_text()]
        if len(tables)!=1: raise ValueError('expected one exchange-office table')
        table=tables[0]
        currencies=[x.get_text(strip=True) for x in table.select('thead .rates-flag .text')]
        row=next(r for r in table.select('tbody tr') if 'Ayrboshlash shoxobchasi' in r.get_text())
        buy=[c.get_text(' ',strip=True) for c in row.select('td')][2:]
        sellrow=row.find_next_sibling('tr')
        if sellrow.select_one('td').get_text(strip=True)!='Sotish': raise ValueError('sell row label changed')
        sell=[c.get_text(' ',strip=True) for c in sellrow.select('td')][1:]
        if len(currencies)!=len(buy) or len(buy)!=len(sell): raise ValueError('column mismatch')
        for c,b,s in zip(currencies,buy,sell): records.append(normalize(**(base|dict(currency=c,buy=b,sell=s))))
    elif source=='ofb':
        tables=soup.select('table.currency-table')
        if len(tables)!=1: raise ValueError('expected one office table')
        heads=[x.get_text(' ',strip=True) for x in tables[0].select('th')]
        if heads!=['Valyuta','Sotib olish','Sotish']: raise ValueError('headers changed')
        for row in tables[0].select('tbody tr'):
            c=row.select_one('[data-label=Currency]').get_text(' ',strip=True)
            match=re.search(r'1\s+(USD|EUR|GBP|CHF|JPY|RUB)',c)
            if not match: raise ValueError('explicit unit/currency missing')
            records.append(normalize(**(base|dict(currency=match[1],
                buy=row.select_one('[data-label=Buy]').get_text(' ',strip=True),
                sell=row.select_one('[data-label=Sell]').get_text(' ',strip=True),
                original_nominal='1',nominal_basis='source_explicit'))))
        # Date adjacent to calculator, not page footer's generic update timestamp.
        dates=[x.get_text(strip=True) for x in soup.select('span.text-primary-100')
               if re.fullmatch(r'\d{2}\.\d{2}\.\d{4}',x.get_text(strip=True))]
        for q in records:
            q['source_time']=dates[0] if len(set(dates))==1 else None
            q['source_time_precision']='effective_date' if q['source_time'] else None
    elif source=='kapitalbank':
        values=nuxt_values(soup)
        for item in values:
            if isinstance(item,dict) and 'bankRate' in item:
                raw={k:values[v] if v>=0 else None for k,v in values[item['bankRate']].items()}
                # scale is NOT nominal: captured JPY scale=0, RUB scale=2.
                records.append(normalize(**(base|dict(currency=raw['currencyCode'],
                    buy=None if raw['buyRate'] is None else str(raw['buyRate']),
                    sell=None if raw['sellRate'] is None else str(raw['sellRate']),
                    source_time=raw.get('lastUpdate'),source_time_precision='datetime_without_offset'))))
                records[-1]['source_metadata']={'scale':raw.get('scale'),'exchangeRateType':raw.get('exchangeRateType')}
        # Ensure selected bankRate values agree with the visible branch table.
        for row in soup.select('tr[data-row-key]'):
            c=row['data-row-key']; match=[q for q in records if q['currency']==c]
            if len(match)!=1: raise ValueError('missing/duplicate bankRate currency')
            from normalize import number
            for field,col in [('buy','buyRate'),('sell','sellRate')]:
                displayed=number(row.select_one(f'[data-col-key={col}]').get_text(' ',strip=True))
                if displayed!=number(match[0]['original'][field]): raise ValueError('HTML/JSON mismatch')
    if not records or not {'USD','EUR','RUB'}.issubset({q['currency'] for q in records}):
        raise ValueError('expected pilot currencies absent')
    if len({q['currency'] for q in records})!=len(records): raise ValueError('duplicate currencies')
    for q in records:
        q['comparison_approved']=False  # Research observations, not licensed production offers.
        q['expires_at']=None
    return records

def run(cycle):
    if not re.fullmatch(r'[a-zA-Z0-9_-]+',cycle): raise ValueError('invalid cycle identifier')
    folder='cycles/'+cycle
    path=ROOT/'evidence'/folder
    if path.exists(): raise ValueError('cycle exists; evidence is immutable')
    snapshot=datetime.now(timezone.utc).isoformat()
    observations=[]; reports=[]
    for source,(_,url) in SOURCES.items():
        meta=capture(source,url,folder)
        report={'source':source,'http_status':meta.get('status'),'retrieved_at':meta['retrieved_at']}
        try:
            if meta.get('status')!=200: raise ValueError(meta.get('error','HTTP failure'))
            records=parse(source,(path/f'{source}.body').read_bytes(),meta,snapshot)
            observations.extend(records)
            report.update(parsed=len(records),valid=sum(q['validation']['status']=='valid' for q in records),
                          quarantined=[{'currency':q['currency'],'issues':q['validation']['issues']} for q in records if q['validation']['status']!='valid'])
        except Exception as exc: report['parse_error']=str(exc)
        reports.append(report)
    (path/'normalized.json').write_text(json.dumps(observations,ensure_ascii=False,indent=2),encoding='utf-8')
    (path/'report.json').write_text(json.dumps(reports,indent=2),encoding='utf-8')
    print(json.dumps(reports,indent=2))

if __name__=='__main__':
    p=argparse.ArgumentParser(); p.add_argument('cycle'); run(p.parse_args().cycle)
