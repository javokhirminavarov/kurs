"""Strict, offline-testable adapters promoted from the verified feasibility probes."""
import hashlib
import json
import re
from decimal import Decimal

from bs4 import BeautifulSoup

from .domain import ADAPTER_VERSION, number, quote
from .bank_adapters import CATALOG, extract, time_fields

SOURCES = {
    "infinbank": ("cbu-75", "https://www.infinbank.com/uz/private/exchange-rates/"),
    "ofb": ("cbu-81", "https://ofb.uz/kursy-valyut"),
    "kapitalbank": ("cbu-69", "https://kapitalbank.uz/personal/exchange-rate"),
    "cbu": (None, "https://cbu.uz/uz/arkhiv-kursov-valyut/json/"),
}
SOURCES.update({sid: (b['bank_id'], b['url']) for sid, b in CATALOG.items()})


class SchemaError(ValueError):
    pass


def _extract(source, body):
    if source not in ('cbu', 'infinbank', 'ofb', 'kapitalbank'):
        return extract(source, body)
    if source == "cbu":
        raw = json.loads(body, parse_float=Decimal)
        if not isinstance(raw, list) or not raw:
            raise SchemaError("expected nonempty CBU array")
        rows = []
        for row in raw:
            if not {"Ccy", "Rate", "Nominal", "Date"} <= row.keys():
                raise SchemaError("CBU required fields changed")
            rows.append(quote(row["Ccy"], reference=row["Rate"], nominal=row["Nominal"],
                              original_nominal=row["Nominal"], kind="reference",
                              definition="cbu_official_reference", geography="UZ",
                              source_time=row["Date"], source_time_precision="effective_date"))
        return rows
    soup = BeautifulSoup(body, "html.parser", from_encoding="utf-8")
    rows = []
    if source == "infinbank":
        tables = [t for t in soup.select("table") if "Ayrboshlash shoxobchasi" in t.get_text()]
        if len(tables) != 1:
            raise SchemaError("expected one exchange-office table")
        table = tables[0]
        currencies = [x.get_text(strip=True) for x in table.select("thead .rates-flag .text")]
        row = next(r for r in table.select("tbody tr") if "Ayrboshlash shoxobchasi" in r.get_text())
        cells = [c.get_text(" ", strip=True) for c in row.select("td")]
        if cells[1] != "Olish":
            raise SchemaError("buy label changed")
        buys = cells[2:]
        sellrow = row.find_next_sibling("tr")
        if sellrow.select_one("td").get_text(strip=True) != "Sotish":
            raise SchemaError("sell label changed")
        sells = [c.get_text(" ", strip=True) for c in sellrow.select("td")][1:]
        if len(currencies) != len(buys) or len(buys) != len(sells):
            raise SchemaError("column mismatch")
        rows = [quote(c, buy=b, sell=s, nominal_basis="unit_one_inferred_pending_bank_confirmation")
                for c, b, s in zip(currencies, buys, sells)]
    elif source == "ofb":
        tables = soup.select("table.currency-table")
        if len(tables) != 1:
            raise SchemaError("expected one office table")
        if [x.get_text(" ", strip=True) for x in tables[0].select("th")] != ["Valyuta", "Sotib olish", "Sotish"]:
            raise SchemaError("headers changed")
        dates = {x.get_text(strip=True) for x in soup.select("span.text-primary-100")
                 if re.fullmatch(r"\d{2}\.\d{2}\.\d{4}", x.get_text(strip=True))}
        if len(dates) != 1:
            raise SchemaError("quote date missing or ambiguous")
        for row in tables[0].select("tbody tr"):
            label = row.select_one("[data-label=Currency]").get_text(" ", strip=True)
            match = re.search(r"(?<![0-9])1\s+(USD|EUR|GBP|CHF|JPY|RUB)\b", label)
            if not match:
                raise SchemaError("explicit unit/currency changed")
            rows.append(quote(match[1], buy=row.select_one("[data-label=Buy]").get_text(" ", strip=True),
                              sell=row.select_one("[data-label=Sell]").get_text(" ", strip=True),
                              original_nominal="1", source_time=next(iter(dates)),
                              source_time_precision="effective_date"))
    elif source == "kapitalbank":
        values = json.loads(soup.select_one("#__NUXT_DATA__").string, parse_float=Decimal)
        for item in values:
            if isinstance(item, dict) and "physicalClients" in item:
                physical = values[item["physicalClients"]]
                raw = {k: values[v] if v >= 0 else None for k, v in values[physical["bankRate"]].items()}
                rows.append(quote(raw["currencyCode"], buy=None if raw["buyRate"] is None else str(raw["buyRate"]),
                                  sell=None if raw["sellRate"] is None else str(raw["sellRate"]),
                                  nominal_basis="unit_one_inferred_pending_bank_confirmation",
                                  source_time=raw["lastUpdate"], source_time_precision="datetime_without_offset",
                                  source_metadata={"scale": raw["scale"], "exchangeRateType": raw["exchangeRateType"]}))
        visible = soup.select("tr[data-row-key]")
        visible_codes = [r["data-row-key"] for r in visible]
        required = {q["currency"] for q in rows if q["buy"] is not None or q["sell"] is not None}
        all_codes = {q["currency"] for q in rows}
        # Captured CNY is null on both sides and intentionally absent from HTML.
        if (not visible or len(visible_codes) != len(set(visible_codes))
                or not required <= set(visible_codes) <= all_codes):
            raise SchemaError("visible/JSON currency set mismatch")
        for row in visible:
            matches = [q for q in rows if q["currency"] == row["data-row-key"]]
            if len(matches) != 1:
                raise SchemaError("duplicate currency")
            for field, col in [("buy", "buyRate"), ("sell", "sellRate")]:
                if number(row.select_one(f"[data-col-key={col}]").get_text(" ", strip=True)) != number(matches[0]["original"][field]):
                    raise SchemaError("HTML/JSON mismatch")
    else:
        raise SchemaError("unknown source")
    return rows


def parse(source, body):
    if not body.strip():
        raise SchemaError("empty response")
    try:
        rows = _extract(source, body)
        currencies = [q["currency"] for q in rows]
        if not {'USD'} <= set(currencies) or len(currencies) != len(set(currencies)):
            raise SchemaError("missing USD or duplicate currencies")
        for q in rows:
            if source in CATALOG:
                q['source_metadata'].update(conditions=CATALOG[source]['conditions'],
                                            page_url=CATALOG[source]['page_url'])
            if source == 'kapitalbank' and q['source_time']:
                q.update(time_fields(q['source_time'], effective_from=True))
                q['effective_at'] = q['effective_at'].isoformat()
            q.update(source_id=source, bank_id=SOURCES[source][0], source_url=SOURCES[source][1],
                     adapter_version=ADAPTER_VERSION, body_hash=hashlib.sha256(body).hexdigest())
        return rows
    except (KeyError, TypeError, AttributeError, IndexError, StopIteration, ValueError) as exc:
        raise SchemaError(f"{source}: {exc}") from exc
