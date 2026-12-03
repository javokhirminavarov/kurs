"""Official staffed-office directories. Pure parsers; never geocode or infer FX."""
import json
import math
import re
from bs4 import BeautifulSoup

from .domain import digest

DIRECTORIES = {
    'cbu-69': ('https://kapitalbank.uz/branches?tab=branch', 'kapital', 20),
    'cbu-75': ('https://www.infinbank.com/uz/private/exchange_offices/', 'infin', 10),
    'cbu-81': ('https://ofb.uz/api/collections/locations/entries?filter[site]=uz&limit=2000', 'ofb', 10),
    'cbu-74': ('https://www.ipotekabank.uz/about/branches/', 'ipoteka', 20),
    'cbu-87': ('https://www.anorbank.uz/api/locations.php?lang=ru', 'anor', 3),
    'cbu-77': ('https://brb.uz/api/locations/branches_uz', 'brb', 10),
    'cbu-10': ('https://ipakyulibank.uz/offices', 'ipak', 5),
    'cbu-5': ('https://www.kdb.uz/uz/individuals/exchange-office', 'kdb', 2),
}

# Source city labels, not coordinate-derived cities. Regions remain separate.
CITY_NAMES = {
    'Toshkent': ['tashkent', 'ташкент', 'toshkent'],
    'Samarqand': ['samarkand', 'самарканд', 'samarqand'],
    'Buxoro': ['bukhara', 'бухара', 'buxoro'],
    'Andijon': ['andijan', 'андижан', 'andijon'],
    'Namangan': ['namangan', 'наманган'],
    'Farg‘ona': ['fergana', 'фергана', "farg'ona", 'farg‘ona', 'fargʻona'],
    'Nukus': ['nukus', 'нукус'], 'Urganch': ['urgench', 'ургенч', 'urganch'],
    'Qarshi': ['qarshi', 'карши'], 'Navoiy': ['navoi', 'навои'],
    'Jizzax': ['jizzax', 'джизак', 'jizzakh'], 'Termiz': ['termez', 'термез', 'termiz'],
    'Guliston': ['guliston', 'гулистан', 'gulistan'],
    'Qo‘qon': ['kokand', 'коканд', "qo'qon", 'qo‘qon'],
    'Chirchiq': ['chirchiq', 'чирчик'], 'Angren': ['angren', 'ангрен'],
    'Olmaliq': ['olmaliq', 'алмалык'], 'Shahrisabz': ['shahrisabz', 'шахрисабз', 'shaxrisabz'],
    'Marg‘ilon': ['маргилан', "marg'ilon", 'marg‘ilon'], 'Xiva': ['хива', 'xiva'],
    'Qo‘ng‘irot': ['кунград', "qo'ng'irot"], 'Jarqo‘rg‘on': ['джаркурган', "jarqo'rg'on"],
    'Chiroqchi': ['чиракчи', 'chiroqchi'], 'Angor': ['ангор', 'angor'], 'Koson': ['касан', 'koson'],
    'Rishton': ['риштан', 'rishton'], 'Nurafshon': ['нурафшан', 'nurafshon'],
    'Hazorasp': ['хазарасп', 'hazorasp'], 'Bekobod': ['бекабад', 'bekobod'],
    'Kitob': ['китаб', 'kitob'], 'G‘uzor': ['гузар', "g'uzor"], 'Urgut': ['ургут', 'urgut'],
    'Chinoz': ['чиназ', 'chinoz'], 'Beruniy': ['беруний', 'beruniy'], 'Quva': ['кува', 'quva'],
    'To‘rtko‘l': ['турткуль', "to'rtko'l"], 'Kattaqo‘rg‘on': ['каттакурган', "kattaqo'rg'on"],
    'Sho‘rchi': ['шурчи', "sho'rchi"], 'Denov': ['денау', 'denov'], 'Mang‘it': ['мангит', "mang'it"],
}


def city_name(value, address=''):
    value = str(value or '').strip()
    candidate = value.casefold().replace('’', "'")
    for name, aliases in CITY_NAMES.items():
        if any(candidate == a or candidate in (f'город {a}', f'{a} shahri', f'{a} sh', f'{a} sh.', f'г. {a}', f'{a} shahar') for a in aliases):
            return name
    # Only explicit city address phrases; never match a street named after a city.
    location = (value + ', ' + address).casefold().replace('’', "'")
    for name, aliases in CITY_NAMES.items():
        for alias in aliases:
            if re.search(r'(?:\bг\.?\s*|город\s+)' + re.escape(alias) + r'\b|\b' + re.escape(alias) + r'\s+(?:sh[.,\s]|shahri|shahar|шаҳри)', location):
                return name
    if value and not re.search(r'viloyat|вилоят|област|respublik|республик', candidate):
        return value
    return None


def coordinates(lat, lon):
    try:
        lat, lon = float(lat), float(lon)
        # Uzbekistan bounding envelope. Inversions are rejected, not silently fixed.
        if math.isfinite(lat) and math.isfinite(lon) and 37 <= lat <= 46 and 55 <= lon <= 74:
            return dict(latitude=lat, longitude=lon)
    except (ValueError, TypeError):
        pass
    return dict(latitude=None, longitude=None)


def record(name, address, *, id=None, city=None, region=None, lat=None, lon=None,
           phone=None, hours=None, fx=None, kind='branch'):
    name, address = str(name or '').strip(), str(address or '').strip()
    if not name or not address:
        raise ValueError('office name/address missing')
    if re.search(r'bankomat|банкомат|\batm\b', name, re.I):
        kind = 'atm'
    return dict(source_branch_id=str(id) if id is not None else None, name=name, address=address,
                city_id=city_name(city, address), region=region or (city if city and re.search(r'viloyat|вилоят|област|respublik', city, re.I) else None), branch_type=kind,
                published_coordinates=coordinates(lat, lon), phone=phone or None,
                ordinary_weekly_hours=hours, fx_service_evidence=dict(published=fx, basis='official_directory'),
                holiday_exceptions=None, opening_status=None, stock=None, verified_branch_quote=None,
                quote_scope='bank_publication_only')


def parse_directory(parser, body):
    soup = BeautifulSoup(body, 'html.parser', from_encoding='utf-8') if parser not in ('ofb', 'anor', 'brb') else None
    rows = []
    if parser == 'kapital':
        values = json.loads(soup.select_one('#__NUXT_DATA__').string)
        def resolve(i, depth=0):
            if depth > 30: raise ValueError('recursive Nuxt data')
            if i < 0: return None
            v = values[i]
            if isinstance(v, dict): return {k: resolve(n, depth+1) for k, n in v.items()}
            if isinstance(v, list): return [resolve(n, depth+1) for n in v]
            return v
        for i, item in enumerate(values):
            if not isinstance(item, dict) or not all(k in item for k in ('latitude', 'longitude', 'services', 'schedule', 'address', 'id')):
                continue
            r = resolve(i)
            if r['type'] != 'BRANCH': continue
            rows.append(record(r['name'], r['address'], id=r['id'], city=(r.get('city') or {}).get('name'),
                               lat=r['latitude'], lon=r['longitude'], phone=r.get('phone'), hours=r['schedule'],
                               fx='CURRENCY_EXCHANGE_BRANCH' in r['services']))
    elif parser == 'infin':
        for tr in soup.select('table tr'):
            c = [x.get_text(' ', strip=True) for x in tr.select('td')]
            if len(c) >= 4 and c[0].isdigit():
                rows.append(record(c[1], c[2], hours=c[3:], fx=True, kind='exchange_office'))
    elif parser == 'ofb':
        data = json.loads(body)
        if data.get('meta', {}).get('last_page', 1) != 1: raise ValueError('unhandled directory pagination')
        for r in data['data']:
            kind = (r.get('location_type') or {}).get('title')
            if kind not in ('BXM', 'BXO', 'Mini-banklar', 'Valyuta almashinuvi'): continue
            coords = (r.get('coords') or ',').split(',')
            rows.append(record(r['title'], ', '.join(str(r[k]) for k in ('city', 'street', 'house') if r.get(k)),
                               id=r['id'], city=r.get('city'), region=(r.get('parent') or {}).get('title'),
                               lat=coords[0], lon=coords[1] if len(coords)==2 else None, phone=r.get('phone'),
                               hours={k:r.get(k) for k in ('work_day_first','work_day_last','work_day_start','work_day_end')},
                               fx=True if kind == 'Valyuta almashinuvi' else None))
    elif parser == 'ipoteka':
        for r in json.loads(soup.select_one('[data-branches]')['data-branches']):
            if r['filial_type'] not in ('BRANCH', 'CBU'): continue
            rows.append(record(r['name'], r['address'], id=r['id'], city=r.get('city'),
                               lat=r.get('latitude'), lon=r.get('longtitude'), hours=r.get('worktime')))
    elif parser == 'anor':
        data = json.loads(body)
        if data.get('success') is not True: raise ValueError('directory unsuccessful')
        for r in data['data']:
            if r['type'] != 'office': continue
            rows.append(record(r['name'], r['address'], id=r['id'], city=r.get('city'), region=r.get('region'),
                               lat=r.get('latitude'), lon=r.get('longitude'), hours=r.get('work_time'), phone=r.get('phone')))
    elif parser == 'brb':
        for r in json.loads(body):
            if r.get('type') != 'office': continue
            coords = r.get('coords') or [None, None]
            rows.append(record(r['title'], r['address'], id=r.get('id'), lat=coords[0], lon=coords[1],
                               phone=r.get('phone'), hours=r.get('hours'), city=r.get('city'),
                               fx=True if 'Valyuta ayirboshlash' in r.get('services_retail', []) else None))
    elif parser == 'ipak':
        for tr in soup.select('table tbody tr'):
            c = [x.get_text(' ', strip=True) for x in tr.select('td')]
            if len(c) == 5:
                rows.append(record(c[1], c[2], hours=c[3] + ' · Hafta kunlari ko‘rsatilmagan', phone=c[4]))
    elif parser == 'kdb':
        for card in soup.select('.exchange-office .card-custom'):
            name = card.select_one('h3')
            if not name: continue
            fields = {}
            for label in card.select('strong'):
                container = label.parent.parent
                value = container.find_next_sibling()
                if value: fields[label.get_text(' ',strip=True)] = value.get_text(' ',strip=True)
            rows.append(record(name.get_text(' ',strip=True), fields['Manzil'], city='Toshkent',
                               phone=fields.get('Telefon'), hours=' · '.join(fields.get(k,'') for k in ('Ish kunlari','Ish vaqti')), fx=True))
    else:
        raise ValueError('unknown directory parser')
    return deduplicate(rows)


def deduplicate(rows):
    result, seen = [], set()
    for r in rows:
        if r['branch_type'] == 'atm': continue
        norm = lambda s: re.sub(r'\W+', '', s.casefold())
        keys = [('name_address', norm(r['name']), norm(r['address']))]
        if r['source_branch_id']: keys.append(('id', r['source_branch_id']))
        if any(k in seen for k in keys): continue
        seen.update(keys)
        r['identity'] = r['source_branch_id'] or digest([norm(r['name']), norm(r['address'])])
        result.append(r)
    return result
