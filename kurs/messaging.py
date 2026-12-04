"""Private-chat capability, attribution, and one welcome per Telegram start update."""
import hmac
import os
import re
from dataclasses import dataclass, field
from datetime import datetime, timezone
from urllib.parse import urlparse

import psycopg
from fastapi import APIRouter, HTTPException, Request

from .db import connect


@dataclass(frozen=True)
class DeliveryConfig:
    mode: str = 'disabled'
    webhook_secret: str = field(default='', repr=False)
    bot_username: str = ''
    mini_app_url: str = ''
    cooldown_seconds: int = 900
    max_event_age: int = 600
    catchup_seconds: int = 7200
    lease_seconds: int = 60
    max_attempts: int = 5
    poll_seconds: int = 10

    def __post_init__(self):
        if self.mode not in ('disabled', 'dry_run', 'live'):
            raise ValueError('Invalid delivery mode')
        if self.webhook_secret and not re.fullmatch(r'[A-Za-z0-9_-]{1,256}', self.webhook_secret):
            raise ValueError('Invalid webhook secret format')
        if self.bot_username and not re.fullmatch(r'[A-Za-z0-9_]{5,32}', self.bot_username):
            raise ValueError('Invalid bot username')
        if self.mini_app_url:
            u = urlparse(self.mini_app_url)
            if u.scheme != 'https' or not u.netloc or u.username or u.password or len(self.mini_app_url) > 300:
                raise ValueError('Mini App link must be a short HTTPS URL')
        for name in ('max_event_age','catchup_seconds','lease_seconds','max_attempts','poll_seconds'):
            if getattr(self, name) <= 0:
                raise ValueError(f'{name} must be positive')
        if self.cooldown_seconds < 0 or self.lease_seconds < 30:
            raise ValueError('Invalid cooldown or lease (minimum 30 seconds)')

    @classmethod
    def from_env(cls):
        return cls(mode=os.getenv('KURS_DELIVERY_MODE', 'disabled'),
                   webhook_secret=os.getenv('KURS_TELEGRAM_WEBHOOK_SECRET', ''),
                   bot_username=os.getenv('KURS_TELEGRAM_BOT_USERNAME', ''),
                   mini_app_url=os.getenv('KURS_MINI_APP_URL', ''),
                   **{k: int(os.getenv('KURS_' + k.upper(), str(v))) for k,v in
                      dict(cooldown_seconds=900,max_event_age=600,catchup_seconds=7200,
                           lease_seconds=60,max_attempts=5,poll_seconds=10).items()})


def delivery_status(dsn, user_id, config):
    with connect(dsn) as conn:
        dest = conn.execute('''SELECT d.status FROM users u JOIN bot_destinations d
            ON d.telegram_id=u.telegram_id WHERE u.id=%s''', (user_id,)).fetchone()
        worker = conn.execute('''SELECT 1 FROM worker_heartbeats WHERE status='running'
            AND delivery_mode='live' AND heartbeat_at > now() - interval '90 seconds' LIMIT 1''').fetchone()
    permission = dest['status'] if dest else 'unverified'
    status = ('bot_unreachable' if permission in ('blocked','unreachable') else
              'setup_required' if permission == 'unverified' else
              'available' if config.mode == 'live' and config.mini_app_url and worker else 'not_activated')
    return dict(status=status, messaging_permission=permission, mode=config.mode,
                bot_entry_url=f'https://t.me/{config.bot_username}?start=notifications' if config.bot_username else None)


def handle_update(conn, update):
    uid = update.get('update_id')
    if type(uid) is not int or not 0 <= uid < 2**63:
        raise HTTPException(422, 'Invalid update ID')
    inserted = conn.execute('INSERT INTO telegram_updates(update_id,outcome) VALUES (%s,\'ignored\') ON CONFLICT DO NOTHING RETURNING update_id', (uid,)).fetchone()
    if not inserted:
        return 'duplicate'
    member = update.get('my_chat_member')
    item = member or update.get('message')
    if not isinstance(item, dict):
        return 'ignored'
    chat, sender = item.get('chat', {}), item.get('from', {})
    if not isinstance(chat, dict) or not isinstance(sender, dict):
        return 'ignored'
    tid = sender.get('id')
    if (chat.get('type') != 'private' or type(tid) is not int or not 0 < tid < 2**52
            or type(chat.get('id')) is not int or chat.get('id') != tid or sender.get('is_bot') is not False):
        return 'ignored'
    status, evidence = None, None
    if member:
        membership_data = member.get('new_chat_member', {})
        membership = membership_data.get('status') if isinstance(membership_data, dict) else None
        if membership in ('kicked','left'):
            status, evidence = 'blocked', 'my_chat_member'
        elif membership == 'member':
            status, evidence = 'available', 'my_chat_member'
    else:
        text = item.get('text', '')
        if isinstance(text, str) and re.match(r'^/start(?:@[A-Za-z0-9_]+)?(?:\s|$)', text):
            status, evidence = 'available', 'private_start'
        elif isinstance(item.get('write_access_allowed'), dict):
            status, evidence = 'available', 'write_access_allowed'
    date = item.get('date')
    if status is None or type(date) is not int or not 0 < date < 253402300800:
        return 'ignored'
    from .analytics import bot_interaction, optional_tracking
    # A welcome must not consume its retry receipt without saving attribution.
    # Other capability updates keep their best-effort analytics behavior.
    with conn.transaction() if evidence == 'private_start' else optional_tracking(conn):
        if evidence == 'private_start':
            conn.execute("SET LOCAL statement_timeout='1500ms'")
        conn.execute('SELECT pg_advisory_xact_lock(%s)', (tid,))
        if evidence == 'private_start':
            parts = item.get('text', '').split()
            bot_interaction(conn, tid, uid, 'start', parts[1] if len(parts) == 2 else None)
        elif evidence == 'my_chat_member':
            old = item.get('old_chat_member', {})
            if status == 'blocked':
                bot_interaction(conn, tid, uid, 'block')
            elif isinstance(old, dict) and old.get('status') in ('kicked', 'left'):
                bot_interaction(conn, tid, uid, 'unblock')
    at = datetime.fromtimestamp(date, timezone.utc)
    # Telegram IDs may restart randomly after a week; order by event time first.
    conn.execute('''INSERT INTO bot_destinations(telegram_id,chat_id,status,evidence,evidence_at,update_id)
        VALUES (%s,%s,%s,%s,%s,%s) ON CONFLICT(telegram_id) DO UPDATE SET
        status=excluded.status,evidence=excluded.evidence,evidence_at=excluded.evidence_at,
        update_id=excluded.update_id,updated_at=now()
        WHERE (excluded.evidence_at,excluded.update_id) > (bot_destinations.evidence_at,bot_destinations.update_id)''',
        (tid, tid, status, evidence, at, uid))
    conn.execute('UPDATE telegram_updates SET outcome=%s WHERE update_id=%s', (evidence,uid))
    return evidence


def router(dsn, config):
    api = APIRouter()

    @api.post('/telegram/webhook')
    async def webhook(request: Request):
        received = request.headers.get('x-telegram-bot-api-secret-token', '')
        if not config.webhook_secret or not hmac.compare_digest(received.encode(), config.webhook_secret.encode()):
            raise HTTPException(403, 'Invalid webhook secret')
        raw = bytearray()
        async for chunk in request.stream():
            raw.extend(chunk)
            if len(raw) > 65536:
                raise HTTPException(413, 'Update too large')
        import json
        try:
            update = json.loads(raw)
        except (ValueError, UnicodeError):
            raise HTTPException(422, 'Invalid update') from None
        if not isinstance(update, dict):
            raise HTTPException(422, 'Invalid update')
        try:
            with connect(dsn) as conn, conn.transaction():
                outcome = handle_update(conn, update)
                if outcome == 'private_start':
                    # Use persisted attribution, never an unverified/functional payload.
                    tracked = conn.execute('SELECT campaign_code FROM telegram_updates WHERE update_id=%s',
                                           (update['update_id'],)).fetchone()
        except psycopg.Error:
            # Roll back the receipt too, so Telegram can retry the same update.
            raise HTTPException(503, 'Bot update temporarily unavailable') from None
        if outcome == 'private_start':
            # The update receipt and attribution commit before Telegram can send
            # this direct webhook reply. Retries never return another sendMessage.
            # This user-requested response does not use the scheduled delivery queue.
            from .message_format import welcome_response
            return welcome_response(update['message']['chat']['id'], tracked['campaign_code'])
        return {'ok': True, 'outcome': outcome}

    return api
