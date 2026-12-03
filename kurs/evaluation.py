"""Shared-policy evaluation and Uzbek plain-text message construction."""
from datetime import datetime, time, timedelta, timezone
from decimal import Decimal
from zoneinfo import ZoneInfo

from .domain import calculate, digest, instant
from .snapshots import read_snapshot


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
    # No Telegram parse mode. Also prevent embedded lines/control characters in names.
    return ' '.join(str(value).split())[:32]


def stamp(value, zone='Asia/Tashkent'):
    return instant(value).astimezone(ZoneInfo(zone)).strftime('%d.%m %H:%M')


def decimal_text(value):
    text = format(Decimal(value), 'f')
    return text.rstrip('0').rstrip('.') if '.' in text else text


def threshold_payload(rule, offer, snap, config, mode):
    bank = plain(snap['names'].get(offer['bank_id'], offer['bank_id']))
    side = 'bank xaridi' if rule['direction'] == 'Sotaman' else 'bank sotuvi'
    text = (('SINTETIK SINOV · ' if mode == 'synthetic' else '') +
            f"Kurs · {rule['currency']} · {rule['direction']}\n{bank}: {offer['rate']} so‘m ({side}).\n"
            f"Shart: {'kamida' if rule['operator']=='gte' else 'ko‘pi bilan'} {decimal_text(rule['target'])} so‘m.\n"
            f"Tekshirildi: {stamp(offer['checked_at'])} (Asia/Tashkent).\n"
            'Qamrab olingan bank ma’lumoti; filialdagi kurs kafolatlanmaydi.\n' + config.mini_app_url)
    return dict(text=text, matched_quote=offer, bank_id=offer['bank_id'], bank_name=bank,
                snapshot_id=snap['id'], observation_time=offer['checked_at'],
                rule_version=rule['evaluation_version'], policy_version=snap['policy_version'])


def preference_fingerprint(p):
    return digest({k: str(p[k]) for k in ('digest_currencies','delivery_time','timezone')})


def digest_payload(p, snap, now, config, mode):
    lines = [('SINTETIK SINOV · ' if mode == 'synthetic' else '') + 'Kurs · kunlik xulosa']
    if snap:
        lines.append(f"Ma’lumotlar to‘plami: {stamp(snap['created_at'], p['timezone'])} ({p['timezone']}).")
        if instant(snap['created_at']).astimezone(ZoneInfo(p['timezone'])).date() < now.astimezone(ZoneInfo(p['timezone'])).date():
            lines.append('Oldingi kundagi tekshirilgan ma’lumotlar; bugungi yangilanish hali e’lon qilinmagan.')
    evidence, expiries = [], []
    for currency in p['digest_currencies']:
        lines.append(currency)
        partial = False
        for direction, label in [('Sotaman','Bank xaridi'),('Sotib olaman','Bank sotuvi')]:
            result = comparison(snap, currency, direction, now, mode)
            if result['offers']:
                o = result['offers'][0]
                name = plain(snap['names'].get(o['bank_id'], o['bank_id']))
                lines.append(f"  {label}: {o['rate']} so‘m — {name}; tekshirildi {stamp(o['checked_at'], p['timezone'])}.")
                evidence.append(o | {'currency': currency, 'direction': direction})
                expiries.append(instant(o['expires_at']))
            else:
                lines.append(f'  {label}: yangi, mos bank taklifi yo‘q.')
            if result['coverage']['excluded']:
                partial = True
        if partial:
            lines.append('  Qamrov qisman: ayrim manbalar mos emas yoki yo‘q.')
        refs = [] if not snap else [q for q in snap['observations'] if q['kind']=='reference' and q['source_id']=='cbu' and q['currency']==currency]
        reference_added = False
        for q in refs:
            try:
                effective = datetime.strptime(q['source_time'], '%d.%m.%Y').date()
                if (q['reference'] is None or Decimal(q['reference']) <= 0 or q['numeric_issues']
                        or instant(q['retrieved_at']) > now or effective > now.astimezone(ZoneInfo('Asia/Tashkent')).date()):
                    continue
                age = 'eskirgan ma’lumot' if instant(q['expires_at']) <= now else 'yangi ma’lumot'
                lines.append(f"  CBU: {q['reference']} so‘m; amal sanasi {q['source_time']} ({age}); bank taklifi emas.")
                reference_added = True
            except (ValueError, TypeError):
                continue
        if not reference_added:
            lines.append('  CBU ma’lumotnomasi mavjud emas.')
    lines.extend([f"Vaqt mintaqasi: {p['timezone']}. Qamrab olingan banklar bo‘yicha.", config.mini_app_url])
    return dict(text='\n'.join(lines), quotes=evidence, snapshot_id=snap['id'] if snap else None), min(expiries) if expiries else None
