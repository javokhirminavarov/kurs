"""Registry extraction and one-request-per-bank homepage survey."""
import json
import re
from concurrent.futures import ThreadPoolExecutor
from urllib.parse import urljoin
from bs4 import BeautifulSoup
from fetch import ROOT, capture

def inspect(key):
    p = ROOT / 'evidence/discovery' / f'{key}.body'
    if not p.exists():
        return {}
    soup = BeautifulSoup(p.read_bytes(), 'html.parser', from_encoding='utf-8')
    links = []
    for a in soup.select('a[href]'):
        title = a.get_text(' ', strip=True)
        href = a['href']
        if re.search(r'currenc|exchang|kurs|valyut|валют|обмен|branch|filial|офис|отделен|bankom|contact|контакт|copyright|прав|terms', title+' '+href, re.I):
            pair = {'text': title[:180], 'href': href}
            if pair not in links:
                links.append(pair)
    for tag in soup(['script','style','noscript']):
        tag.decompose()
    txt = soup.get_text(' ', strip=True)
    (ROOT/'evidence/discovery'/f'{key}.text.txt').write_text(txt,encoding='utf-8')
    fragments = [txt[max(0,m.start()-120):m.start()+1100] for m in list(re.finditer(r'USD|Покупка|Sotib olish',txt))[:5]]
    return {'links': links, 'rate_fragments': fragments}

def registry():
    soup = BeautifulSoup((ROOT/'evidence/discovery/cbu-registry.body').read_bytes(),'html.parser',from_encoding='utf-8')
    rows = []
    for a in soup.select('a.structure'):
        name = a.select_one('.structure__title').get_text(' ',strip=True)
        spans = [x.get_text(' ',strip=True) for x in a.select('li span')]
        site = spans[2]
        if not site.startswith('http'): site = 'https://'+site
        rows.append({'bank_id':'cbu-'+spans[1].split(',')[0], 'official_name':name,
                     'license_raw':spans[1], 'website':site,
                     'cbu_detail_url':urljoin('https://cbu.uz',a['href'])})
    (ROOT/'registry.json').write_text(json.dumps(rows,ensure_ascii=False,indent=2),encoding='utf-8')
    return rows

if __name__ == '__main__':
    rows=registry()
    def work(row):
        key=row['bank_id']
        meta=capture(key,row['website'])
        row.update(inspection=meta, discovery=inspect(key))
        print(key, meta.get('status'), row['website'], flush=True)
        return row
    with ThreadPoolExecutor(max_workers=4) as ex:
        results=list(ex.map(work,rows))
    (ROOT/'homepage-survey.json').write_text(json.dumps(results,ensure_ascii=False,indent=2),encoding='utf-8')
