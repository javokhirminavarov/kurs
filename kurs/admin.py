"""Authenticated admin metrics and the small, in-app-only support inbox."""
from decimal import Decimal
from typing import Literal
from uuid import UUID

import psycopg
from fastapi import APIRouter, Depends, Header, HTTPException, Query, Request
from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from .analytics import campaign_statistics, event, is_admin, optional_tracking, statistics
from .auth import current_session
from .db import connect
from .snapshots import compare


class Input(BaseModel):
    model_config = ConfigDict(extra='forbid', hide_input_in_errors=True)


class EventInput(Input):
    kind: Literal['interaction', 'bank_open', 'map_open', 'directions']


class Calculation(Input):
    currency: str = Field(pattern='^[A-Z]{3}$')
    direction: Literal['Sotaman', 'Sotib olaman']
    amount: str = Field(max_length=50)
    snapshot_id: UUID | None = None


class Campaign(Input):
    name: str = Field(min_length=1, max_length=100)
    code: str = Field(pattern='^[A-Za-z0-9_-]{1,48}$')
    spend: Decimal | None = Field(default=None, ge=0, le=99999999999999, decimal_places=2, allow_inf_nan=False)
    currency: str | None = Field(default=None, pattern='^[A-Z]{3}$')

    @model_validator(mode='after')
    def valid(self):
        if not self.name.strip() or (self.spend is None) != (self.currency is None):
            raise ValueError('Provide name and both spend and currency, or neither')
        return self


class Message(Input):
    body: str = Field(min_length=1, max_length=2000)

    @field_validator('body')
    @classmethod
    def plain_text(cls, value):
        value = value.strip()
        if not value or any(ord(c) < 32 and c not in '\n\t' for c in value):
            raise ValueError('Message must contain plain text')
        return value


class Read(Input):
    through_id: int = Field(ge=0, le=2**63-1)


def thread(conn, user_id, before=None):
    conversation = conn.execute('SELECT * FROM support_conversations WHERE user_id=%s', (user_id,)).fetchone()
    messages = conn.execute('''SELECT id,body,from_admin,created_at FROM support_messages
        WHERE user_id=%s AND id < %s ORDER BY id DESC LIMIT 51''', (user_id, before or 2**63-1)).fetchall()
    return dict(conversation=conversation, messages=list(reversed(messages[:50])),
                next_before=messages[49]['id'] if len(messages)>50 else None)


def send_message(conn, user_id, sender_id, body, key, from_admin):
    # Serialize per sender for global rate/idempotency limits, then per thread.
    conn.execute('SELECT id FROM users WHERE id=%s FOR UPDATE', (sender_id,))
    previous = conn.execute('SELECT * FROM support_messages WHERE sender_id=%s AND request_key=%s', (sender_id, key)).fetchone()
    if previous:
        if previous['user_id'] != user_id or previous['body'] != body or previous['from_admin'] != from_admin:
            raise HTTPException(409, 'Submission key already used')
        return dict(id=previous['id'])
    count = conn.execute('''SELECT count(*) AS n FROM support_messages WHERE sender_id=%s
        AND created_at > now()-interval '1 hour' ''', (sender_id,)).fetchone()['n']
    minute = conn.execute('''SELECT count(*) AS n FROM support_messages WHERE sender_id=%s
        AND created_at > now()-interval '1 minute' ''', (sender_id,)).fetchone()['n']
    if count >= (120 if from_admin else 20) or minute >= (20 if from_admin else 5):
        raise HTTPException(429, 'Too many messages; try again later')
    if from_admin:
        if not conn.execute('SELECT user_id FROM support_conversations WHERE user_id=%s FOR UPDATE', (user_id,)).fetchone():
            raise HTTPException(404, 'Conversation not found')
    else:
        conn.execute('INSERT INTO support_conversations(user_id) VALUES (%s) ON CONFLICT DO NOTHING', (user_id,))
        conn.execute('SELECT user_id FROM support_conversations WHERE user_id=%s FOR UPDATE', (user_id,))
    row = conn.execute('''INSERT INTO support_messages(user_id,sender_id,from_admin,body,request_key)
        VALUES (%s,%s,%s,%s,%s) RETURNING id''', (user_id, sender_id, from_admin, body, key)).fetchone()
    conn.execute('''UPDATE support_conversations SET updated_at=now(),resolved=CASE WHEN %s THEN resolved ELSE false END
        WHERE user_id=%s''', (from_admin, user_id))
    if not from_admin:
        with optional_tracking(conn):
            event(conn, user_id, 'support_sent', key)
    return row


def mark_read(conn, user_id, through, admin):
    # Only acknowledge the last message actually displayed. Concurrent new replies
    # remain unread; an arbitrary future ID cannot suppress future unread badges.
    row = conn.execute('SELECT id FROM support_messages WHERE user_id=%s AND id=%s', (user_id, through)).fetchone()
    if not row:
        raise HTTPException(404, 'Message not found')
    column = 'admin_read_id' if admin else 'user_read_id'
    conn.execute(f'UPDATE support_conversations SET {column}=greatest({column},%s) WHERE user_id=%s', (through, user_id))
    return {'ok': True}


def router(dsn, config, delivery_config):
    api = APIRouter()

    def reader(request: Request):
        return current_session(request, dsn, config)

    def writer(request: Request):
        return current_session(request, dsn, config, write=True)

    def admin_read(session=Depends(reader)):
        if not is_admin(session['telegram_id']):
            raise HTTPException(403, 'Admin access required')
        return session

    def admin_write(session=Depends(writer)):
        return admin_read(session)

    @api.get('/admin/statistics')
    def stats(days: int = Query(7, ge=1, le=30), session=Depends(admin_read)):
        with connect(dsn) as conn, conn.transaction():
            conn.execute('SET TRANSACTION ISOLATION LEVEL REPEATABLE READ READ ONLY')
            return statistics(conn, days)

    @api.get('/admin/campaigns')
    def campaigns(days: int = Query(7, ge=1, le=30), offset: int = Query(0, ge=0, le=10000), session=Depends(admin_read)):
        with connect(dsn) as conn, conn.transaction():
            conn.execute('SET TRANSACTION ISOLATION LEVEL REPEATABLE READ READ ONLY')
            return campaign_statistics(conn, days, offset, delivery_config.bot_username)

    @api.post('/admin/campaigns', status_code=201)
    def create_campaign(body: Campaign, session=Depends(admin_write)):
        with connect(dsn) as conn:
            try:
                return conn.execute('''INSERT INTO campaigns(code,name,spend,currency) VALUES (%s,%s,%s,%s)
                    RETURNING *''', (body.code, body.name.strip(), body.spend, body.currency)).fetchone()
            except psycopg.errors.UniqueViolation:
                raise HTTPException(409, 'Campaign code already exists') from None

    @api.put('/admin/campaigns/{code}')
    def edit_campaign(code: str, body: Campaign, session=Depends(admin_write)):
        if body.code != code:
            raise HTTPException(422, 'Campaign code is immutable')
        with connect(dsn) as conn:
            row = conn.execute('UPDATE campaigns SET name=%s,spend=%s,currency=%s WHERE code=%s RETURNING *',
                               (body.name.strip(), body.spend, body.currency, code)).fetchone()
            if not row:
                raise HTTPException(404, 'Campaign not found')
            return row

    @api.post('/analytics/events', status_code=204)
    def interaction(body: EventInput, idempotency_key: UUID = Header(), session=Depends(writer)):
        # Bounded per-user event volume. Retries succeed without another insertion.
        try:
            with connect(dsn) as conn, optional_tracking(conn):
                conn.execute('SELECT id FROM users WHERE id=%s FOR UPDATE', (session['user_id'],))
                count = conn.execute("SELECT count(*) AS n FROM interaction_events WHERE user_id=%s AND created_at>now()-interval '1 minute'", (session['user_id'],)).fetchone()['n']
                if count < 120:
                    event(conn, session['user_id'], body.kind, idempotency_key)
        except psycopg.Error:
            pass

    @api.post('/analytics/calculation')
    def calculation(body: Calculation, idempotency_key: UUID = Header(), session=Depends(writer)):
        result = compare(body.currency, body.direction, body.amount, mode='public',
                         snapshot_id=str(body.snapshot_id) if body.snapshot_id else None, dsn=dsn, public_only=True)
        if result['offers']:
            try:
                with connect(dsn) as conn, optional_tracking(conn):
                    conn.execute('SELECT id FROM users WHERE id=%s FOR UPDATE', (session['user_id'],))
                    count = conn.execute("SELECT count(*) AS n FROM interaction_events WHERE user_id=%s AND created_at>now()-interval '1 minute'", (session['user_id'],)).fetchone()['n']
                    if count < 120:
                        event(conn, session['user_id'], 'calculation', idempotency_key)
            except psycopg.Error:
                pass
        return result

    @api.get('/support/unread')
    def unread(session=Depends(reader)):
        with connect(dsn) as conn:
            return conn.execute('''SELECT count(*) AS unread FROM support_messages m JOIN support_conversations c USING(user_id)
                WHERE m.user_id=%s AND m.from_admin AND m.id>c.user_read_id''', (session['user_id'],)).fetchone()

    @api.get('/support/conversation')
    def own_thread(before: int | None = Query(None, gt=0, le=2**63-1), session=Depends(reader)):
        with connect(dsn) as conn:
            return thread(conn, session['user_id'], before)

    @api.post('/support/messages', status_code=201)
    def own_message(body: Message, idempotency_key: UUID = Header(), session=Depends(writer)):
        with connect(dsn) as conn, conn.transaction():
            return send_message(conn, session['user_id'], session['user_id'], body.body, idempotency_key, False)

    @api.post('/support/read')
    def own_read(body: Read, session=Depends(writer)):
        with connect(dsn) as conn:
            return mark_read(conn, session['user_id'], body.through_id, False)

    @api.get('/admin/conversations')
    def conversations(offset: int = Query(0, ge=0, le=10000), session=Depends(admin_read)):
        with connect(dsn) as conn:
            rows = conn.execute('''SELECT c.*,u.first_name,m.body AS preview,
                EXISTS(SELECT 1 FROM support_messages x WHERE x.user_id=c.user_id AND NOT x.from_admin AND x.id>c.admin_read_id) AS unread
                FROM support_conversations c JOIN users u ON u.id=c.user_id
                JOIN LATERAL (SELECT left(body,120) AS body FROM support_messages WHERE user_id=c.user_id ORDER BY id DESC LIMIT 1) m ON true
                ORDER BY c.updated_at DESC,c.user_id LIMIT 31 OFFSET %s''', (offset,)).fetchall()
            return dict(items=rows[:30], next_offset=offset+30 if len(rows)>30 else None)

    @api.get('/admin/conversations/{user_id}')
    def admin_thread(user_id: UUID, before: int | None = Query(None, gt=0, le=2**63-1), session=Depends(admin_read)):
        with connect(dsn) as conn:
            return thread(conn, user_id, before)

    @api.post('/admin/conversations/{user_id}/messages', status_code=201)
    def reply(user_id: UUID, body: Message, idempotency_key: UUID = Header(), session=Depends(admin_write)):
        with connect(dsn) as conn, conn.transaction():
            return send_message(conn, user_id, session['user_id'], body.body, idempotency_key, True)

    @api.post('/admin/conversations/{user_id}/read')
    def admin_mark_read(user_id: UUID, body: Read, session=Depends(admin_write)):
        with connect(dsn) as conn:
            return mark_read(conn, user_id, body.through_id, True)

    @api.post('/admin/conversations/{user_id}/resolve')
    def resolve(user_id: UUID, session=Depends(admin_write)):
        with connect(dsn) as conn:
            row = conn.execute('UPDATE support_conversations SET resolved=true WHERE user_id=%s RETURNING user_id', (user_id,)).fetchone()
            if not row:
                raise HTTPException(404, 'Conversation not found')
            return {'ok': True}

    return api
