from decimal import Decimal
from typing import Literal
from uuid import UUID, uuid4
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from fastapi import APIRouter, Depends, Header, HTTPException, Request, Response
from pydantic import BaseModel, ConfigDict, Field, StrictBool, field_validator

from .auth import COOKIE, check_origin, csrf_token, current_session, issue_session, verify_init_data
from .db import connect
from .domain import digest, jsonable
from .messaging import delivery_status
from .analytics import is_admin, event, optional_tracking

CURRENCIES = ('USD', 'EUR', 'RUB', 'GBP', 'CHF', 'JPY', 'KZT', 'CNY')
Currency = Literal['USD', 'EUR', 'RUB', 'GBP', 'CHF', 'JPY', 'KZT', 'CNY']


class Input(BaseModel):
    model_config = ConfigDict(extra='forbid', hide_input_in_errors=True)


class TelegramInput(Input):
    init_data: str = Field(min_length=1, max_length=16384)


class Preferences(Input):
    daily_enabled: StrictBool = False
    digest_currencies: list[Currency] = Field(default=['USD'], min_length=1, max_length=8)
    delivery_time: str = Field(default='09:00', pattern=r'^([01][0-9]|2[0-3]):[0-5][0-9]$')
    timezone: str = Field(default='Asia/Tashkent', max_length=100)
    conditional_enabled: StrictBool = False

    @field_validator('digest_currencies')
    @classmethod
    def distinct(cls, value):
        if len(value) != len(set(value)):
            raise ValueError('duplicate currencies')
        return value

    @field_validator('timezone')
    @classmethod
    def valid_timezone(cls, value):
        try:
            ZoneInfo(value)
        except (ValueError, ZoneInfoNotFoundError):
            raise ValueError('unknown IANA timezone') from None
        return value


class RuleInput(Input):
    currency: Currency
    direction: Literal['Sotaman', 'Sotib olaman']
    bank_id: str | None = Field(default=None, max_length=100)
    operator: Literal['gte', 'lte']
    target: str = Field(pattern=r'^[0-9]{1,20}(\.[0-9]{1,18})?$', max_length=39)
    recurring: StrictBool = False
    paused: StrictBool = False

    @field_validator('target')
    @classmethod
    def positive(cls, value):
        if Decimal(value) <= 0:
            raise ValueError('target must be positive')
        return value


def rule_view(row):
    return {k: format(v, 'f') if isinstance(v, Decimal) else str(v) if isinstance(v, UUID) else v
            for k, v in row.items() if k not in ('user_id','armed','baseline_required','evidence','last_event_at')}


def preferences_view(row):
    return {**{k: v for k, v in row.items() if k not in ('user_id', 'delivery_time')},
            'delivery_time': row['delivery_time'].strftime('%H:%M')}


def catalog(conn, public_only=False):
    # Supported coverage is not approval. Evaluation must later apply public eligibility.
    return conn.execute("""SELECT b.id, b.name, array_agg(DISTINCT o.currency ORDER BY o.currency) AS currencies
        FROM banks b JOIN sources s ON s.bank_id=b.id JOIN observations o ON o.source_id=s.id
        JOIN source_policies p ON p.id=s.active_policy_id
        WHERE NOT b.synthetic AND NOT s.synthetic AND s.kind='commercial' AND o.currency=ANY(%s)
        AND (NOT %s OR (NOT s.suspended AND p.rules->>'distribution'='public'
            AND p.rules->'product_approved'='true'::jsonb
            AND p.rules->'unit_approved'='true'::jsonb AND p.rules->'geography_approved'='true'::jsonb))
        GROUP BY b.id,b.name ORDER BY b.name""", (list(CURRENCIES), public_only)).fetchall()


def validate_bank(conn, body, public_only=False):
    if body.bank_id is not None and not any(b['id'] == body.bank_id and body.currency in b['currencies'] for b in catalog(conn, public_only)):
        raise HTTPException(422, 'Unsupported bank for this currency')


def router(dsn, config, delivery_config, *, public_only=False):
    api = APIRouter()

    def read_session(request: Request):
        return current_session(request, dsn, config)

    def write_session(request: Request):
        return current_session(request, dsn, config, write=True)

    @api.post('/auth/telegram')
    def login(body: TelegramInput, request: Request, response: Response):
        check_origin(request, config)
        identity = verify_init_data(body.init_data, config.bot_token)
        result = issue_session(identity, body.init_data, request, response, dsn, config)
        result['delivery'] = delivery_status(dsn, result['user']['id'], delivery_config)
        return result

    @api.get('/auth/me')
    def me(request: Request, session=Depends(read_session)):
        return {'is_admin': is_admin(session['telegram_id']), 'user': {'id': str(session['user_id']), 'first_name': session['first_name']},
                'expires_at': session['expires_at'], 'csrf_token': csrf_token(request.cookies[COOKIE]), 'launch_digest': session['launch_digest'],
                'delivery': delivery_status(dsn, session['user_id'], delivery_config)}

    @api.post('/auth/logout', status_code=204)
    def logout(response: Response, session=Depends(write_session)):
        with connect(dsn) as conn:
            conn.execute('UPDATE sessions SET revoked_at=now() WHERE token_hash=%s', (session['token_hash'],))
        response.delete_cookie(COOKIE, path='/', secure=config.secure_cookie, httponly=True, samesite='strict')

    @api.get('/notifications/options')
    def options(session=Depends(read_session)):
        with connect(dsn) as conn:
            return {'currencies': CURRENCIES, 'banks': catalog(conn, public_only), 'eligibility': 'apply_public_policy_at_evaluation'}

    @api.get('/notifications/preferences')
    def preferences(session=Depends(read_session)):
        with connect(dsn) as conn:
            return preferences_view(conn.execute('SELECT * FROM notification_preferences WHERE user_id=%s', (session['user_id'],)).fetchone())

    @api.put('/notifications/preferences')
    def save_preferences(body: Preferences, session=Depends(write_session)):
        with connect(dsn) as conn, conn.transaction():
            previous = conn.execute('SELECT * FROM notification_preferences WHERE user_id=%s FOR UPDATE', (session['user_id'],)).fetchone()
            row = conn.execute('''UPDATE notification_preferences SET daily_enabled=%s,digest_currencies=%s,
                delivery_time=%s,timezone=%s,conditional_enabled=%s,updated_at=now() WHERE user_id=%s RETURNING *''',
                (body.daily_enabled, body.digest_currencies, body.delivery_time, body.timezone, body.conditional_enabled, session['user_id'])).fetchone()
            if (body.daily_enabled and not previous['daily_enabled']) or (body.conditional_enabled and not previous['conditional_enabled']):
                with optional_tracking(conn):
                    event(conn, session['user_id'], 'notification_enabled', uuid4())
                    for kind in ('daily', 'conditional'):
                        if getattr(body, kind + '_enabled') and not previous[kind + '_enabled']:
                            conn.execute('''INSERT INTO notification_enablements(user_id,kind)
                                VALUES (%s,%s) ON CONFLICT DO NOTHING''', (session['user_id'], kind))
            return preferences_view(row)

    @api.get('/notifications/rules')
    def rules(session=Depends(read_session)):
        with connect(dsn) as conn:
            return [rule_view(r) for r in conn.execute('SELECT * FROM alert_rules WHERE user_id=%s ORDER BY created_at,id', (session['user_id'],)).fetchall()]

    @api.get('/notifications/rules/{rule_id}')
    def rule(rule_id: UUID, session=Depends(read_session)):
        with connect(dsn) as conn:
            row = conn.execute('SELECT * FROM alert_rules WHERE id=%s AND user_id=%s', (rule_id, session['user_id'])).fetchone()
            if not row:
                raise HTTPException(404, 'Rule not found')
            return rule_view(row)

    @api.post('/notifications/rules', status_code=201)
    def create_rule(body: RuleInput, idempotency_key: UUID = Header(), session=Depends(write_session)):
        with connect(dsn) as conn, conn.transaction():
            # User row serializes concurrent retries; receipt and rule commit together.
            conn.execute('SELECT id FROM users WHERE id=%s FOR UPDATE', (session['user_id'],))
            fingerprint = digest(body.model_dump())
            receipt = conn.execute('SELECT * FROM rule_save_receipts WHERE user_id=%s AND key=%s', (session['user_id'], idempotency_key)).fetchone()
            if receipt:
                if receipt['request_hash'] != fingerprint:
                    raise HTTPException(409, 'Save key already used for different content')
                row = conn.execute('SELECT * FROM alert_rules WHERE id=%s AND user_id=%s', (receipt['rule_id'], session['user_id'])).fetchone()
                if not row:
                    raise HTTPException(409, 'Previously saved rule was deleted')
                return rule_view(row)
            validate_bank(conn, body, public_only)
            rule_id = uuid4()
            row = conn.execute('''INSERT INTO alert_rules(id,user_id,currency,direction,bank_id,operator,target,recurring,paused)
                VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s) RETURNING *''', (rule_id, session['user_id'], body.currency,
                body.direction, body.bank_id, body.operator, Decimal(body.target), body.recurring, body.paused)).fetchone()
            conn.execute('INSERT INTO rule_save_receipts(user_id,key,request_hash,rule_id) VALUES (%s,%s,%s,%s)',
                         (session['user_id'], idempotency_key, fingerprint, rule_id))
            return rule_view(row)

    @api.put('/notifications/rules/{rule_id}')
    def update_rule(rule_id: UUID, body: RuleInput, session=Depends(write_session)):
        with connect(dsn) as conn, conn.transaction():
            if not conn.execute('SELECT id FROM alert_rules WHERE id=%s AND user_id=%s FOR UPDATE', (rule_id, session['user_id'])).fetchone():
                raise HTTPException(404, 'Rule not found')
            validate_bank(conn, body, public_only)
            row = conn.execute('''UPDATE alert_rules SET currency=%s,direction=%s,bank_id=%s,operator=%s,target=%s,
                recurring=%s,paused=%s,updated_at=now() WHERE id=%s AND user_id=%s RETURNING *''',
                (body.currency, body.direction, body.bank_id, body.operator, Decimal(body.target), body.recurring,
                 body.paused, rule_id, session['user_id'])).fetchone()
            return rule_view(row)

    @api.delete('/notifications/rules/{rule_id}', status_code=204)
    def delete_rule(rule_id: UUID, session=Depends(write_session)):
        with connect(dsn) as conn:
            row = conn.execute('DELETE FROM alert_rules WHERE id=%s AND user_id=%s RETURNING id', (rule_id, session['user_id'])).fetchone()
            if not row:
                raise HTTPException(404, 'Rule not found')

    return api
