"""Authenticated admin metrics and support inbox with durable reply notices."""
from datetime import timedelta
from typing import Literal
from uuid import UUID

import psycopg
from fastapi import APIRouter, Depends, Header, HTTPException, Query, Request
from pydantic import BaseModel, ConfigDict, Field, field_validator

from .analytics import campaign_statistics, event, is_admin, optional_tracking, statistics
from .auth import current_session
from .db import connect
from .domain import utcnow
from .message_format import support_reply_payload
from .worker import enqueue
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


def thread(conn, user_id, before=None, *, admin=False, delivery_config=None):
    conversation = conn.execute('SELECT * FROM support_conversations WHERE user_id=%s', (user_id,)).fetchone()
    messages = conn.execute('''SELECT m.id,m.body,m.from_admin,m.created_at,
        (m.from_admin AND m.user_read_at IS NULL) AS unread
        FROM support_messages m JOIN support_conversations c USING(user_id)
        WHERE m.user_id=%s AND m.id < %s ORDER BY m.id DESC LIMIT 51''', (user_id, before or 2**63-1)).fetchall()
    if admin:
        notices = {r['support_reply_id']: r for r in conn.execute('''SELECT e.support_reply_id,
            e.status,e.reason,o.status AS delivery_status,o.last_reason,o.attempts
            FROM notification_events e LEFT JOIN notification_outbox o ON o.id=e.id
            WHERE e.support_reply_id=ANY(%s::bigint[])''',
            ([m['id'] for m in messages[:50] if m['from_admin']],)).fetchall()}
        for message in messages[:50]:
            if not message['from_admin']:
                continue
            notice = notices.get(message['id'])
            if notice:
                message['notification'] = dict(status=notice['delivery_status'] or notice['status'],
                    reason=notice['last_reason'] or notice['reason'], attempts=notice['attempts'] or 0,
                    mode=delivery_config.mode if delivery_config else 'disabled')
            else:
                message['notification'] = dict(status='not_queued')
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
    if from_admin:
        now = utcnow()
        enqueue(conn, user_id=user_id, kind='support_reply', key=f"support_reply:{row['id']}",
                support_reply_id=row['id'], payload=support_reply_payload(), now=now,
                expiry=now+timedelta(days=7), mode='public')
    else:
        with optional_tracking(conn):
            event(conn, user_id, 'support_sent', key)
    return row


def mark_read(conn, user_id, through, admin):
    # Users acknowledge exactly the displayed message. Earlier offscreen/paginated
    # replies and concurrent replies remain unread. Admin inbox keeps its watermark.
    row = conn.execute('SELECT id FROM support_messages WHERE user_id=%s AND id=%s', (user_id, through)).fetchone()
    if not row:
        raise HTTPException(404, 'Message not found')
    if admin:
        conn.execute('UPDATE support_conversations SET admin_read_id=greatest(admin_read_id,%s) WHERE user_id=%s', (through, user_id))
    else:
        conn.execute('''UPDATE support_messages SET user_read_at=COALESCE(user_read_at,now())
            WHERE user_id=%s AND id=%s AND from_admin''', (user_id, through))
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
            return campaign_statistics(conn, days, offset)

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
            return conn.execute('''SELECT count(*) AS unread FROM support_messages
                WHERE user_id=%s AND from_admin AND user_read_at IS NULL''', (session['user_id'],)).fetchone()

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
            return thread(conn, user_id, before, admin=True, delivery_config=delivery_config)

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
