"""Official bank formats checked against captured pages and their public scripts.

Each selector fixes the product and direction; no heuristic price guessing.
Only USD/EUR/RUB are promoted from the expanded roster.
"""
import json
import re
from datetime import datetime, timezone
from decimal import Decimal
from pathlib import Path
from zoneinfo import ZoneInfo

from bs4 import BeautifulSoup

from .domain import number, quote

CATALOG = json.loads(Path(__file__).with_name('bank_catalog.json').read_text('utf-8'))
TARGET = {'USD', 'EUR', 'RUB'}
NUMERIC_CODES = {'840': 'USD', '978': 'EUR', '643': 'RUB'}
ZONE = ZoneInfo('Asia/Tashkent')


def text(node):
    if node is None:
        raise ValueError('required rate element missing')
    return node.get_text(' ', strip=True)


def clean(value):
    if value is None:
        return None
    value = str(value).strip().replace(',', '.')
    if value in ('', '-', '—', 'n/a'):
        return None
    parsed = number(value)
    return None if parsed == 0 else value


def time_fields(value, *, date_only=False, effective_from=False):
    if not value:
        return {}
    raw = str(value)
    if date_only:
        for fmt in ('%d.%m.%Y', '%Y-%m-%d', '%d-%m-%Y'):
            try:
                date = datetime.strptime(raw, fmt)
                return dict(source_time=date.strftime('%d.%m.%Y'), source_time_precision='effective_date',
                            source_metadata={'source_date_raw': raw})
            except ValueError:
                pass
        raise ValueError('unrecognized source date')
    try:
        dt = datetime.fromisoformat(raw.replace('Z', '+00:00'))
    except ValueError:
        dt = datetime.strptime(raw, '%d.%m.%Y %H:%M:%S')
    # Offset-free local bank publications use Uzbekistan civil time; preserve raw.
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=ZONE)
    return dict(source_time=raw, source_time_precision='effective_from' if effective_from else 'datetime',
                source_timezone=str(dt.tzinfo), effective_at=dt)


def make(code, buy, sell, *, scale=1, nominal='1', stamp=None, date_only=False,
         effective_from=False, metadata=None, definition='retail_exchange_office'):
    fields = time_fields(stamp, date_only=date_only, effective_from=effective_from)
    fields['source_metadata'] = fields.get('source_metadata', {}) | (metadata or {})
    values = [clean(buy), clean(sell)]
    if scale != 1:
        fields['source_metadata'].update(raw_buy=str(buy), raw_sell=str(sell), monetary_scale=scale)
        values = [format(number(v) / Decimal(scale), 'f') if v else None for v in values]
    return quote(code, buy=values[0], sell=values[1], nominal=nominal,
                 original_nominal=str(nominal), nominal_basis='official_page_unit_convention',
                 definition=definition, **fields)


def date_in(node):
    found = re.search(r'\b\d{2}[.-]\d{2}[.-]\d{4}\b', text(node))
    if not found:
        raise ValueError('rate date missing')
    return found[0].replace('-', '.')


def table_rows(table, buy_col=1, sell_col=2, **kwargs):
    rows = []
    for tr in table.select('tr'):
        cells = tr.find_all('td', recursive=False)
        if len(cells) < max(buy_col, sell_col) + 1:
            continue
        code = re.search(r'\b(USD|EUR|RUB)\b', text(cells[0]))
        if code:
            rows.append(make(code[0], text(cells[buy_col]), text(cells[sell_col]), **kwargs))
    return rows


def extract(source, body):
    if source in {'brb', 'hamkorbank', 'xalqbank', 'ziraatbank', 'sqb', 'tengebank',
                  'agrobank', 'openbank', 'universalbank', 'asakabank', 'hayotbank'}:
        data = json.loads(body, parse_float=Decimal)
        if source == 'brb':
            if data['success'] is not True:
                raise ValueError('bank feed unsuccessful')
            return [make(r['code'], r['buy'], r['sell'], scale=100, stamp=data['updated_at'])
                    for r in data['data'] if r['code'] in TARGET]
        if source == 'hamkorbank':
            return [make(r['currency_char'], r['buying_rate'], r['selling_rate'], scale=100,
                         stamp=r['begin_date'], effective_from=True,
                         metadata={'published_at': r['created_at'], 'amount_tier': 'base'})
                    for r in data['data'] if r['currency_char'] in TARGET
                    and str(r['destination_code']) == '2' and r['begin_sum_i'] == 0]
        if source == 'xalqbank':
            return [make(r['title'], r['BUYING_RATE'], r['SELLING_RATE'],
                         stamp=r['DATE_BEGIN'], effective_from=True)
                    for r in data if r['title'] in TARGET and r['DESTINATION'] == 2]
        if source == 'ziraatbank':
            return [make(r['name'], r['value'], r['oldValue']) for r in data if r['name'] in TARGET]
        if source == 'sqb':
            if data['success'] is not True:
                raise ValueError('bank feed unsuccessful')
            return [make(r['code'], r['buy'], r['sell'], scale=100, nominal=str(r['unit']))
                    for r in data['data']['offline'] if r['code'] in TARGET and r['type'] == 'offline']
        if source == 'tengebank':
            current = data['personal'][0]
            return [make(c, r['buy'], r['sell'], stamp=current['date'], date_only=True)
                    for c, r in current['currency'].items() if c in TARGET]
        if source == 'agrobank':
            blocks = [b for s in data['data']['sections'] for b in s['blocks'] if b['type'] == 'currency-rates']
            if len(blocks) != 1:
                raise ValueError('expected one retail currency block')
            return [make(r['alpha3'], r['buy'], r['sale'], stamp=r['updated'])
                    for r in blocks[0]['content']['items'] if r['alpha3'] in TARGET]
        if source == 'openbank':
            return [make(r['ccy1'], r['buyRate'], r['sellRate'], definition='mobile_conversion')
                    for r in data if r['ccy1'] in TARGET and r['ccy2'] == 'UZS']
        if source == 'universalbank':
            if data['result']['successful'] is not True:
                raise ValueError('bank feed unsuccessful')
            return [make(NUMERIC_CODES[r['code']], r['buyingRate'], r['sellingRate'], nominal=r['nominal'],
                         stamp=r['rateDate'], date_only=True,
                         metadata={'source_stale': r['isStale'], 'confirmed_at': r['confirmedAt'],
                                   'source_time_raw': r['datetime'], 'scope': 'head_office'})
                    for r in data['items'] if r['code'] in NUMERIC_CODES]
        if source == 'asakabank':
            # The first page contains all three requested currencies, including RUB sell-only.
            rows = [make(r['short_name'], r['purchase'], r['sale'], stamp=r['modified_date'])
                    for r in data['results'] if r['short_name'] in TARGET and r['currency_type_name'] == 'Individual']
            if {r['currency'] for r in rows} != TARGET:
                raise ValueError('requested currencies missing from feed page')
            return rows
        if source == 'hayotbank':
            return [make(NUMERIC_CODES[str(r['currency']['code'])], r['buy'], r['sell'], stamp=r['actualDate'])
                    for r in data['data'] if str(r['currency']['code']) in NUMERIC_CODES and r['active']
                    and r['type']['category'] == 'INDIVIDUAL' and r['type']['title']['en'] == 'In exchange offices']

    soup = BeautifulSoup(body, 'html.parser', from_encoding='utf-8')
    if source in {'turonbank', 'mkbank', 'aloqabank', 'poytaxtbank'}:
        groups = soup.select('.exchange__group[data-tabs-target="tab1"]')
        if not groups:
            raise ValueError('exchange-office tab missing')
        # Responsive/header copies must agree; select the explicit office/Tashkent tab.
        batches = [table_rows(g.select_one('table'), stamp=date_in(g), date_only=True) for g in groups]
        if any(b != batches[0] for b in batches):
            raise ValueError('duplicate office tables disagree')
        # Preserve the full timestamp as well as its effective date.
        for q in batches[0]:
            m = re.search(r'\d{2}\.\d{2}\.\d{4} \d{2}:\d{2}:\d{2}', text(groups[0]))
            if m:
                fields = time_fields(m[0])
                fields['effective_at'] = fields['effective_at'].isoformat()
                q.update(fields)
        return batches[0]
    if source == 'trastbank':
        table = soup.select_one('table.exchange-box__table')
        return table_rows(table, stamp=date_in(table.parent), date_only=True)
    if source == 'nbu':
        section = soup.select_one('[data-currentcollection="individuals_exchange_rates"]')
        rows = []
        for item in section.select('.currency_03_currency-item'):
            c = text(item.select_one('.currency_03_currency-item-curerncies'))
            if c in TARGET:
                prices = item.select('.currency_03_currency-item-price')
                if len(prices) != 2:
                    raise ValueError('buy/sell column mismatch')
                rows.append(make(c, text(prices[0]), text(prices[1]), stamp=date_in(section), date_only=True))
        return rows
    if source == 'garantbank':
        date = re.search(r'Yangilandi\s+(\d{2}-\d{2}-\d{4})', text(soup))[1]
        return [make(r['data-ccy'], r['data-buy'], r['data-sell'], stamp=date, date_only=True)
                for r in soup.select('#exchange-01-panel [data-ccy]') if r['data-ccy'] in TARGET]
    if source == 'octobank':
        block = soup.select_one('.widgets_01_currency-wrapper')
        rows = []
        for item in block.select('.widgets_01_currency-item-wrapper'):
            c = text(item.select_one('h6'))
            if c in TARGET:
                values = item.select('.widgets_01_currency-item-paragraph')
                rows.append(make(c, text(values[0]), text(values[1]), stamp=date_in(block), date_only=True))
        return rows
    if source == 'asiaalliance':
        block = soup.select_one('.exchange-info')
        rows = []
        for item in block.select('[data-tabs-target^="tab-BANK-"]'):
            c = item['data-tabs-target'].split('-')[-1]
            if c in TARGET:
                values = [text(x).removesuffix(' uzs') for x in item.select('.exchange-info__value')]
                rows.append(make(c, values[0], values[1], stamp=date_in(block), date_only=True))
        return rows
    if source == 'apexbank':
        return [make(r['data-rate-row'].upper(), text(r.select_one('.js-rate-buy')),
                     text(r.select_one('.js-rate-sell')), stamp=text(soup.select_one('.js-rate-refreshed-date')), date_only=True)
                for r in soup.select('[data-rate-row]') if r['data-rate-row'].upper() in TARGET]
    if source == 'kdbbank':
        table = soup.select_one('#kdb table.d-lg-none')
        rows = []
        for r in table.select('tbody tr'):
            c = text(r.select_one('th'))
            if c in TARGET:
                buy, sell = text(r.select_one('td')).split(' / ')
                rows.append(make(c, buy, sell))
        return rows
    if source == 'ipotekabank':
        return table_rows(soup.select_one('table.currency-table'))
    if source == 'anorbank':
        table = soup.select_one('#desktop_currencies_table')
        block = table.select_one('.accordion__head .block-container')
        date = re.search(r'обновлен\s+(\d{2}\.\d{2}\.\d{4})', text(soup))[1]
        rows = [make('USD', text(block.select_one('.block-1')), text(block.select_one('.block-2')), stamp=date, date_only=True)]
        for r in table.select(':scope > tbody > tr'):
            cells = r.find_all('td', recursive=False)
            if len(cells) == 4:
                match = re.search(r'\b(EUR|RUB)\b', text(cells[0]))
                if match:
                    rows.append(make(match[0], text(cells[1]), text(cells[2]), stamp=date, date_only=True))
        return rows
    if source == 'davrbank':
        # The bank publishes an old office date: retain it, never use today's date.
        m = re.search(r'Bank ofislarida.*?Yangilandi:\s*(\d+)-([\wʻ‘]+),\s*(\d{4})', text(soup))
        months = ['yanvar','fevral','mart','aprel','may','iyun','iyul','avgust','sentabr','oktabr','noyabr','dekabr']
        date = f'{int(m[1]):02d}.{months.index(m[2])+1:02d}.{m[3]}'
        return table_rows(soup.select_one('table'), buy_col=3, sell_col=2, stamp=date, date_only=True)
    if source == 'ipakyuli':
        values = json.loads(soup.select_one('#__NUXT_DATA__').string, parse_float=Decimal)
        tabs = [x for x in values if isinstance(x, dict) and 'rates' in x and 'name' in x and values[x['name']] == 'Kassada']
        if len(tabs) != 1:
            raise ValueError('cash-office tab missing or ambiguous')
        tab = tabs[0]
        stamp = datetime.fromtimestamp(values[tab['lastUpdated']], timezone.utc).isoformat()
        rows = []
        for idx in values[tab['rates']]:
            r = values[idx]; c = values[r['code_name']]; rate = values[r['rate']]
            if c in TARGET:
                rows.append(make(c, values[rate['buy']], values[rate['sell']], scale=100, stamp=stamp))
        return rows
    raise ValueError('no verified adapter')
