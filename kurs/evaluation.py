"""Shared-policy evaluation and Uzbek Telegram message construction."""
from datetime import datetime, time, timedelta, timezone
from decimal import Decimal
from zoneinfo import ZoneInfo

from .domain import calculate, digest, instant
from .snapshots import read_snapshot
from .message_format import CURRENCY_UNITS, safe, telegram_options


def snapshot_for(conn, dsn, mode):
    try:
        snap = read_snapshot(mode, dsn=dsn)
    except LookupError:
        return None
    active = {r['id']: r for r in conn.execute('''SELECT s.id,s.synthetic,p.id AS policy_id,p.rules
        FROM sources s JOIN source_policies p ON p.id=s.active_policy_id''').fetchall()}
    # A revoked or replaced policy cannot authorize a notification via an older snapshot.
    for source, policy in snap['source_policies'].items():
        current = active.get(source)
        if (not current or current['policy_id'] != policy['policy_id']
                or current['synthetic'] != (mode == 'synthetic')):
            policy['distribution'] = 'revoked'
    snap['names'] = {r['id']: r['name'] for r in conn.execute('SELECT id,name FROM banks').fetchall()}
    return snap


def comparison(snap, currency, direction, now, mode):
    if not snap:
        return {'offers': [], 'coverage': {'excluded': []}}
    observations = snap['observations']
    if mode == 'public':
        # Daily quote validity includes collection grace; notification freshness
        # after 09:00 nevertheless requires this collection's observations.
        boundary = collection_boundary(now)
        observations = [q for q in observations if
                        not snap['source_policies'][q['source_id']].get('freshness_schedule')
                        or instant(q['retrieved_at']) >= boundary]
    return calculate(observations, snap['source_policies'], snapshot_id=snap['id'],
                     now=now, currency=currency, direction=direction, amount='1', mode=mode)


def collection_boundary(now):
    zone = ZoneInfo('Asia/Tashkent')
    local = now.astimezone(zone)
    boundary = datetime.combine(local.date(), time(9), zone)
    if local < boundary:
        boundary -= timedelta(days=1)
    return boundary.astimezone(timezone.utc)


def publication_ready(snap, now, mode):
    return bool(snap and (mode != 'public' or
                         collection_boundary(now) <= instant(snap['created_at']) <= now))


def matches(rule, offer):
    rate, target = Decimal(offer['rate']), Decimal(rule['target'])
    return rate >= target if rule['operator'] == 'gte' else rate <= target


def evaluate(rule, snap, now, mode):
    result = comparison(snap, rule['currency'], rule['direction'], now, mode)
    offers = [o for o in result['offers'] if rule['bank_id'] is None or o['bank_id'] == rule['bank_id']]
    matching = [o for o in offers if matches(rule, o)]
    evidence = dict(rule['evidence'])
    if matching:
        # Remember all contributing sources, including ones lost on later snapshots.
        evidence.update({o['source_id']: o['checked_at'] for o in offers})
        return 'true', matching[0], evidence
    if not offers:
        return 'unknown', None, evidence
    available = {o['source_id']: o for o in offers}
    required = set(evidence)
    if rule['bank_id'] is None:
        expected_distribution = 'synthetic_only' if mode == 'synthetic' else 'public'
        required |= {s for s,p in snap['source_policies'].items() if p['kind'] == 'commercial'
                     and p['distribution'] == expected_distribution}
    else:
        required |= {q['source_id'] for q in snap['observations'] if q['bank_id'] == rule['bank_id'] and q['kind'] == 'commercial'}
    # Nonmatching must cover the retained universe with observations newer than the match.
    if not required <= available.keys() or any(instant(available[s]['checked_at']) <= instant(at) for s,at in evidence.items()):
        return 'unknown', None, evidence
    return 'false', None, {}


def plain(value):
    # Keep bank labels bounded and prevent embedded lines/control characters.
    return ' '.join(str(value).split())[:32]


def stamp(value, zone='Asia/Tashkent'):
    return instant(value).astimezone(ZoneInfo(zone)).strftime('%d.%m.%Y, %H:%M')


def decimal_text(value):
    text = format(Decimal(value), 'f')
    return text.rstrip('0').rstrip('.') if '.' in text else text


def threshold_payload(rule, offer, snap, config, mode):
    bank = plain(snap['names'].get(offer['bank_id'], offer['bank_id']))
    text = (('SINTETIK SINOV · ' if mode == 'synthetic' else '') +
            '<b>Siz belgilagan shart bajarildi</b>\n\n'
            f"<b>{safe(rule['currency'])} · {safe(rule['direction'])}</b>\n"
            f"{safe(bank)}: <b>{decimal_text(offer['rate'])}</b> so‘m\n"
            f"Shart: {decimal_text(rule['target'])} so‘m yoki {'undan yuqori' if rule['operator']=='gte' else 'undan past'}\n\n"
            f"Tekshirildi: {stamp(offer['checked_at'])} (Toshkent)")
    return dict(text=text, **telegram_options('threshold'), matched_quote=offer, bank_id=offer['bank_id'], bank_name=bank,
                snapshot_id=snap['id'], observation_time=offer['checked_at'],
                rule_version=rule['evaluation_version'], policy_version=snap['policy_version'])


def preference_fingerprint(p):
    return digest({k: str(p[k]) for k in ('digest_currencies','delivery_time','timezone')})


def freshness_line(quotes, now, zone):
    if not quotes:
        return 'Yangi kurslar mavjud emas.'
    times = sorted({instant(q['checked_at']).astimezone(ZoneInfo(zone)) for q in quotes})
    first, last = times[0], times[-1]
    # A range describes separate retrievals, never a fictitious shared batch time.
    value = stamp(first, zone)
    if first != last:
        if first.strftime('%Y%m%d%H%M') == last.strftime('%Y%m%d%H%M'):
            value = first.strftime('%d.%m.%Y, %H:%M:%S') + '–' + last.strftime('%H:%M:%S')
        else:
            value += '–' + (last.strftime('%H:%M') if first.date() == last.date() else stamp(last, zone))
    old = first.date() < now.astimezone(ZoneInfo(zone)).date()
    return f"Tekshirildi: {value} ({'Toshkent' if zone == 'Asia/Tashkent' else safe(zone)})" + (' · Oldingi kun ma’lumotlari.' if old else '')


def digest_payload(p, snap, now, config, mode):
    lines = [('SINTETIK SINOV · ' if mode == 'synthetic' else '') + '<b>Kunlik valyuta kurslari</b>',
             now.astimezone(ZoneInfo(p['timezone'])).strftime('%d.%m.%Y')]
    evidence, expiries = [], []
    for currency in p['digest_currencies']:
        lines.extend(['', f"<b>{safe(currency)} · 1 {safe(CURRENCY_UNITS.get(currency, currency))}</b>"])
        for direction in ('Sotaman', 'Sotib olaman'):
            result = comparison(snap, currency, direction, now, mode)
            if result['offers']:
                o = result['offers'][0]
                name = plain(snap['names'].get(o['bank_id'], o['bank_id']))
                lines.append(f"{direction}: <b>{decimal_text(o['rate'])}</b> so‘m — {safe(name)}")
                evidence.append(o | {'currency': currency, 'direction': direction})
                expiries.append(instant(o['expires_at']))
            else:
                lines.append(f'{direction}: yangi kurs mavjud emas.')
    lines.extend(['', freshness_line(evidence, now, p['timezone'])])
    return dict(text='\n'.join(lines), **telegram_options('digest'), quotes=evidence,
                snapshot_id=snap['id'] if snap else None), min(expiries) if expiries else None
