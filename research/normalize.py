"""Exact-decimal feasibility contract and snapshot comparison (no service)."""
import re
from datetime import datetime
from decimal import Decimal, InvalidOperation, Inexact, localcontext

MISSING = {None, '', '-', '—', 'n/a'}

def number(raw, comma=False):
    if raw is None or (isinstance(raw,str) and raw.strip() in MISSING):
        return None
    if not isinstance(raw, (str, int, Decimal)) or isinstance(raw, bool):
        raise ValueError('decimal string required; binary floats prohibited')
    value = str(raw).strip()
    # Only documented thousands separators; reject bad grouping and mixed punctuation.
    sep = ',' if comma else '.'
    pattern = r'[+-]?(?:[0-9]+|[0-9]{1,3}(?:[ \u00a0\u202f][0-9]{3})+)(?:' + re.escape(sep) + r'[0-9]+)?'
    if not re.fullmatch(pattern, value):
        raise ValueError('malformed decimal')
    value = re.sub(r'[ \u00a0\u202f]', '', value)
    if comma: value = value.replace(',', '.')
    try:
        result = Decimal(value)
    except InvalidOperation as exc:
        raise ValueError('malformed decimal') from exc
    if not result.is_finite(): raise ValueError('non-finite decimal')
    return result

def normalize(*, bank_id, source_id, currency, buy, sell, nominal, source_url,
              retrieved_at, definition, applicability, source_time=None,
              source_time_precision=None, source_timezone=None, kind='commercial',
              reference=None, comma=False, nominal_basis='source_explicit',
              original_nominal=None, snapshot_id=None):
    result = dict(bank_id=bank_id, source_id=source_id, currency=currency,
                  quote_currency='UZS', kind=kind, definition=definition,
                  applicability=applicability, source_url=source_url,
                  source_time=source_time, source_time_precision=source_time_precision,
                  source_timezone=source_timezone, retrieved_at=retrieved_at,
                  snapshot_id=snapshot_id, original={'buy':buy,'sell':sell,
                  'reference':reference,'nominal':original_nominal},
                  effective_nominal=str(nominal) if nominal is not None else None,
                  nominal_basis=nominal_basis)
    issues=[]
    try:
        unit=number(nominal)
        if unit is None or unit <= 0: raise ValueError('missing/non-positive nominal')
    except ValueError:
        unit=None
        issues.append('invalid_nominal')
    if not isinstance(currency,str) or not re.fullmatch('[A-Z]{3}',currency): issues.append('invalid_currency')
    for label,raw in [('buy',buy),('sell',sell),('reference',reference)]:
        value=None
        try:
            parsed=number(raw,comma)
            if parsed is not None:
                if parsed <= 0: raise ValueError('non-positive')
                if unit is not None:
                    with localcontext() as ctx:
                        ctx.prec=50
                        ctx.traps[Inexact]=True
                        value=parsed/unit
        except (ValueError, Inexact):
            issues.append('invalid_'+label)
        result[label+'_uzs_per_unit']=format(value,'f') if value is not None else None
    bid=result['buy_uzs_per_unit']; ask=result['sell_uzs_per_unit']
    if bid is not None and ask is not None:
        if Decimal(bid)>Decimal(ask): issues.append('buy_exceeds_sell')
        elif Decimal(ask)-Decimal(bid)>Decimal(ask)*Decimal('0.25'):
            issues.append('spread_over_25_percent_review')
    if kind=='commercial' and bid is None and ask is None:
        issues.append('no_commercial_sides')
    if kind=='reference' and result['reference_uzs_per_unit'] is None:
        issues.append('missing_reference')
    result['validation']={'status':'quarantine' if issues else 'valid','issues':issues}
    return result

def rank(records, *, snapshot_id, as_of, currency, direction, amount, product,
         geography='bank_publication'):
    """Caller supplies ONE immutable snapshot and precomputed expiry instants."""
    if direction not in ('Sotaman','Sotib olaman'): raise ValueError('unknown direction')
    qty=number(amount)
    if qty is None or qty<=0: raise ValueError('positive amount required')
    if as_of.tzinfo is None: raise ValueError('as_of must include timezone')
    if any(q['snapshot_id']!=snapshot_id for q in records):
        raise ValueError('mixed snapshots')
    side='buy_uzs_per_unit' if direction=='Sotaman' else 'sell_uzs_per_unit'
    eligible=[]
    for q in records:
        if (q['kind']!='commercial' or q['currency']!=currency or
            q['definition']!=product or q['applicability']!=geography or
            q['validation']['status']!='valid' or q[side] is None or
            not q.get('comparison_approved',False) or not q.get('expires_at')):
            continue
        expiry=datetime.fromisoformat(q['expires_at'])
        retrieved=datetime.fromisoformat(q['retrieved_at'])
        if expiry.tzinfo is None or retrieved.tzinfo is None:
            raise ValueError('timestamps must include timezone')
        if expiry<=as_of or retrieved>as_of: continue
        if q.get('effective_at'):
            effective=datetime.fromisoformat(q['effective_at'])
            if effective.tzinfo is None: raise ValueError('effective_at must include timezone')
            if effective>as_of: continue
        with localcontext() as ctx:
            ctx.prec=50
            ctx.traps[Inexact]=True
            total=qty*Decimal(q[side])
        eligible.append({'bank_id':q['bank_id'],'rate':q[side],
                         'total_uzs':format(total,'f'),'snapshot_id':snapshot_id})
    return sorted(eligible,key=lambda q: ((-1 if direction=='Sotaman' else 1)*Decimal(q['rate']),q['bank_id']))
