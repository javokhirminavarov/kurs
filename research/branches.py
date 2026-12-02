"""Offline branch evidence extraction. No geocoding or inferred branch quotes."""
import json
from collections import Counter
from decimal import Decimal
from bs4 import BeautifulSoup
from fetch import ROOT
from probe import nuxt_values

D=ROOT/'evidence/discovery'
def read(key): return json.loads((D/f'{key}.body').read_text(encoding='utf-8'))
def meta(key): return json.loads((D/f'{key}.meta.json').read_text(encoding='utf-8'))
def coord(lat,lon):
    try:
        return Decimal('37')<=Decimal(str(lat))<=Decimal('46') and Decimal('55')<=Decimal(str(lon))<=Decimal('74')
    except Exception: return False

def extract():
    records=[]
    key='branches-69'; m=meta(key)
    values=nuxt_values(BeautifulSoup((D/f'{key}.body').read_bytes(),'html.parser'))
    def resolve(index):
        if index<0: return None
        v=values[index]
        if isinstance(v,dict): return {k:resolve(i) for k,i in v.items()}
        if isinstance(v,list): return [resolve(i) for i in v]
        return v
    seen=set()
    for i,item in enumerate(values):
        if isinstance(item,dict) and all(k in item for k in ['latitude','longitude','services','schedule','address','id']):
            row=resolve(i)
            if row['type']!='BRANCH' or row['id'] in seen: continue
            seen.add(row['id'])
            records.append(dict(bank_id='cbu-69',branch_id=row['id'],name=row['name'],
                address=row['address'],city=row.get('city'),region=None,
                latitude=str(row['latitude']),longitude=str(row['longitude']),phone=row.get('phone'),
                schedule=row['schedule'],exchange_service_published='CURRENCY_EXCHANGE_BRANCH' in row['services'],
                services_raw=row['services'],branch_quote=None,stock=None,
                coordinates_plausible=coord(row['latitude'],row['longitude']),
                source_url=m['url'],retrieved_at=m['retrieved_at']))
    key='branches-81-json'; m=meta(key); raw=read(key)
    for row in raw['data']:
        typ=(row.get('location_type') or {}).get('title')
        if typ not in ['BXM','BXO','Mini-banklar','Valyuta almashinuvi']: continue
        coords=(row.get('coords') or ',').split(',')
        records.append(dict(bank_id='cbu-81',branch_id=row['id'],name=row['title'],
            address=', '.join(str(row[k]) for k in ['city','street','house'] if row.get(k)),
            city=row.get('city'),region=(row.get('parent') or {}).get('title'),
            latitude=coords[0],longitude=coords[1] if len(coords)==2 else None,
            phone=row.get('phone'),schedule={k:row.get(k) for k in ['work_day_first','work_day_last','work_day_start','work_day_end','work_aday_start','work_aday_end']},
            exchange_service_published=True if typ=='Valyuta almashinuvi' else None,
            services_raw=[typ],branch_quote=None,stock=None,
            review_flags=['category_name_conflict'] if 'Bankomat' in row['title'] else [],
            coordinates_plausible=len(coords)==2 and coord(*coords),
            source_url=m['url'],retrieved_at=m['retrieved_at'],code_cbu=row.get('code_cbu')))
    key='branches-75'; m=meta(key)
    soup=BeautifulSoup((D/f'{key}.body').read_bytes(),'html.parser',from_encoding='utf-8')
    for tr in soup.select('table tr'):
        cells=[c.get_text(' ',strip=True) for c in tr.select('td')]
        if len(cells)<4 or not cells[0].isdigit(): continue
        records.append(dict(bank_id='cbu-75',branch_id=None,source_row_number=cells[0],
            name=cells[1],address=cells[2],city=None,region=None,latitude=None,longitude=None,
            phone=None,schedule_raw=cells[3:],exchange_service_published=True,
            branch_quote=None,stock=None,coordinates_plausible=False,
            source_url=m['url'],retrieved_at=m['retrieved_at']))
    summary={'records_by_bank':dict(Counter(q['bank_id'] for q in records)),
        'ofb_api_pagination':raw.get('meta'),
        'kapital_cities':dict(Counter(q['city']['name'] for q in records if q['bank_id']=='cbu-69')),
        'ofb_categories':dict(Counter((r.get('location_type') or {}).get('title','unknown') for r in raw['data'])),
        'coordinate_failures':[{'bank_id':q['bank_id'],'name':q['name']} for q in records if q['latitude'] is not None and not q['coordinates_plausible']]}
    (ROOT/'branch-samples.json').write_text(json.dumps(records,ensure_ascii=False,indent=2,default=str),encoding='utf-8')
    (ROOT/'branch-summary.json').write_text(json.dumps(summary,ensure_ascii=False,indent=2),encoding='utf-8')
    print(json.dumps(summary,ensure_ascii=False,indent=2))
    print('SAMPLES',json.dumps([next(q for q in records if q['bank_id']==b) for b in ['cbu-69','cbu-81','cbu-75']],ensure_ascii=False,indent=2,default=str))
if __name__=='__main__': extract()
