"""Small, payload-free first-party metrics. Never called by background reads."""
import logging
import os
import re
from contextlib import contextmanager
from datetime import datetime, timedelta, timezone
from uuid import NAMESPACE_URL, uuid5
from zoneinfo import ZoneInfo

import psycopg

MEANINGFUL = ('bank_open', 'calculation', 'map_open', 'notification_enabled')
FEATURES = ('bank_open', 'calculation', 'map_open', 'directions', 'notification_enabled', 'support_sent')


def configured_ids(name):
    value = os.getenv(name, '').strip()
    if not value:
        return set()
    parts = value.split(',')
    # A malformed allowlist fails closed, never partially grants access.
    if any(not re.fullmatch(r'[1-9][0-9]{0,15}', p.strip()) or int(p) >= 2**52 for p in parts):
        return set()
    return {int(p) for p in parts}


def is_admin(telegram_id):
    return telegram_id in configured_ids('KURS_ADMIN_TELEGRAM_IDS')


def excluded_ids():
    return sorted(configured_ids('KURS_ADMIN_TELEGRAM_IDS') | configured_ids('KURS_ANALYTICS_TEST_TELEGRAM_IDS'))


def period_bounds(days, now=None):
    if days not in (1, 7, 30):
        raise ValueError('Invalid period')
    now = now or datetime.now(timezone.utc)
    midnight = now.astimezone(ZoneInfo('Asia/Tashkent')).replace(hour=0, minute=0, second=0, microsecond=0)
    return (midnight - timedelta(days=days - 1)).astimezone(timezone.utc), now


@contextmanager
def optional_tracking(conn):
    try:
        with conn.transaction():
            conn.execute("SET LOCAL statement_timeout='1500ms'")
            yield
    except psycopg.Error:
        # No inputs, SQL values, secrets or message content in logs.
        logging.getLogger(__name__).warning('analytics_write_unavailable')


def event(conn, user_id, kind, key):
    conn.execute('''INSERT INTO interaction_events(user_id,kind,dedup_key) VALUES (%s,%s,%s)
        ON CONFLICT DO NOTHING''', (user_id, kind, key))


def campaign_code(value):
    # Functional entry points are not advertising codes. Preserve case otherwise.
    if (not isinstance(value, str) or not re.fullmatch(r'[A-Za-z0-9_-]{1,64}', value)
            or value.casefold() in {'notifications', 'support'}
            or value.casefold().startswith('support_')):
        return None
    return value


def observe_campaign(conn, value):
    code = campaign_code(value)
    if code:
        conn.execute('INSERT INTO campaigns(code,name) VALUES (%s,%s) ON CONFLICT DO NOTHING', (code, code))
    return code


def acquisition(conn, tid, code, source):
    conn.execute('''INSERT INTO acquisition_sources(telegram_id,campaign_code,source)
        VALUES (%s,%s,%s) ON CONFLICT DO NOTHING''', (tid, code, source))


def arrival(conn, tid, code, channel, key, is_returning):
    if code:
        conn.execute('''INSERT INTO campaign_arrivals(telegram_id,campaign_code,channel,dedup_key,is_returning)
            VALUES (%s,%s,%s,%s,%s) ON CONFLICT DO NOTHING''', (tid, code, channel, str(key), is_returning))


def app_launch(conn, identity, user, launch_digest):
    tid = identity['telegram_id']
    code = observe_campaign(conn, identity.get('start_param'))
    known_bot = conn.execute('SELECT 1 FROM bot_destinations WHERE telegram_id=%s', (tid,)).fetchone()
    if user['new_user'] and not known_bot:
        acquisition(conn, tid, code, 'app')
    else:
        acquisition(conn, tid, None, 'existing')
    # A bot campaign carries into a subsequent app launch for up to 30 days.
    # It never overwrites the immutable first acquisition source.
    if not identity.get('start_param'):
        previous = conn.execute('''SELECT campaign_code FROM telegram_updates WHERE telegram_id=%s
            AND interaction='start' AND received_at >= now()-interval '30 days'
            ORDER BY received_at DESC,update_id DESC LIMIT 1''', (tid,)).fetchone()
        code = previous['campaign_code'] if previous else None
    arrival(conn, tid, code, 'app', launch_digest, not user['new_user'] or bool(known_bot))
    event(conn, user['id'], 'app_open', uuid5(NAMESPACE_URL, launch_digest))


def bot_interaction(conn, tid, update_id, kind, payload=None):
    conn.execute('UPDATE telegram_updates SET telegram_id=%s,interaction=%s WHERE update_id=%s', (tid, kind, update_id))
    if kind == 'start':
        code = observe_campaign(conn, payload)
        existing = conn.execute('''SELECT 1 FROM users WHERE telegram_id=%s
            UNION ALL SELECT 1 FROM bot_destinations WHERE telegram_id=%s LIMIT 1''', (tid, tid)).fetchone()
        acquisition(conn, tid, None if existing else code, 'existing' if existing else 'bot')
        conn.execute('UPDATE telegram_updates SET campaign_code=%s WHERE update_id=%s', (code, update_id))
        arrival(conn, tid, code, 'bot', update_id, bool(existing))


def statistics(conn, days):
    start, end = period_bounds(days)
    args = dict(start=start, end=end, excluded=excluded_ids(), meaningful=list(MEANINGFUL))
    # One repeatable-read snapshot is supplied by the caller. Every activity scan
    # is date bounded; campaign list and conversation reads are paginated separately.
    users = conn.execute('''SELECT count(*) AS new_users FROM users
        WHERE created_at >= %(start)s AND created_at < %(end)s AND NOT(telegram_id=ANY(%(excluded)s::bigint[]))''', args).fetchone()
    activity = conn.execute('''SELECT count(DISTINCT e.user_id) AS active_users,
        count(DISTINCT e.user_id) FILTER(WHERE u.created_at < %(start)s) AS returning_users,
        count(DISTINCT e.user_id) FILTER(WHERE e.kind=ANY(%(meaningful)s)) AS meaningful_users
        FROM interaction_events e JOIN users u ON u.id=e.user_id
        WHERE e.created_at >= %(start)s AND e.created_at < %(end)s AND NOT(u.telegram_id=ANY(%(excluded)s::bigint[]))''', args).fetchone()
    optins = conn.execute('''SELECT count(*) FILTER(WHERE daily_enabled) AS daily,
        count(*) FILTER(WHERE conditional_enabled) AS conditional
        FROM notification_preferences p JOIN users u ON u.id=p.user_id
        WHERE NOT(u.telegram_id=ANY(%(excluded)s::bigint[]))''', args).fetchone()
    features = conn.execute('''SELECT e.kind,count(*) AS actions,count(DISTINCT user_id) AS users
        FROM interaction_events e JOIN users u ON u.id=e.user_id
        WHERE e.created_at >= %(start)s AND e.created_at < %(end)s AND NOT(u.telegram_id=ANY(%(excluded)s::bigint[]))
        GROUP BY e.kind''', args).fetchall()
    new_daily = conn.execute('''SELECT (created_at AT TIME ZONE 'Asia/Tashkent')::date AS day,count(*) AS new_users
        FROM users WHERE created_at >= %(start)s AND created_at < %(end)s
        AND NOT(telegram_id=ANY(%(excluded)s::bigint[])) GROUP BY 1''', args).fetchall()
    active_daily = conn.execute('''SELECT (e.created_at AT TIME ZONE 'Asia/Tashkent')::date AS day,count(DISTINCT user_id) AS active_users
        FROM interaction_events e JOIN users u ON u.id=e.user_id WHERE e.created_at >= %(start)s AND e.created_at < %(end)s
        AND NOT(u.telegram_id=ANY(%(excluded)s::bigint[])) GROUP BY 1''', args).fetchall()
    chart = []
    for i in range(days):
        day = start.astimezone(ZoneInfo('Asia/Tashkent')).date() + timedelta(days=i)
        chart.append(dict(day=day, new_users=next((r['new_users'] for r in new_daily if r['day']==day), 0),
                          active_users=next((r['active_users'] for r in active_daily if r['day']==day), 0)))
    bot = conn.execute('''SELECT interaction,count(*) AS actions,count(DISTINCT telegram_id) AS users
        FROM telegram_updates WHERE received_at >= %(start)s AND received_at < %(end)s AND interaction IS NOT NULL
        AND NOT(telegram_id=ANY(%(excluded)s::bigint[])) GROUP BY interaction''', args).fetchall()
    deliveries = conn.execute('''SELECT a.outcome,count(*) AS attempts,count(DISTINCT e.user_id) AS users
        FROM delivery_attempts a JOIN notification_events e ON e.id=a.event_id JOIN users u ON u.id=e.user_id
        WHERE a.started_at >= %(start)s AND a.started_at < %(end)s AND e.data_mode='public'
        AND NOT(u.telegram_id=ANY(%(excluded)s::bigint[])) GROUP BY a.outcome''', args).fetchall()
    began = conn.execute('SELECT tracking_started_at FROM analytics_settings').fetchone()['tracking_started_at']
    return dict(start=start, end=end, timezone='Asia/Tashkent', tracking_started_at=began,
                **users, **activity, current_optins=optins, features=features, chart=chart, bot=bot, deliveries=deliveries)


def campaign_statistics(conn, days, offset):
    start, end = period_bounds(days)
    args = dict(start=start, end=end, excluded=excluded_ids())
    rows = conn.execute('''SELECT code FROM campaigns c
        WHERE EXISTS(SELECT 1 FROM campaign_arrivals a WHERE a.campaign_code=c.code
            AND NOT(a.telegram_id=ANY(%s::bigint[])))
        ORDER BY created_at DESC,code LIMIT 21 OFFSET %s''', (args['excluded'], offset)).fetchall()
    result = []
    for row in rows[:20]:
        args['code'] = row['code']
        arrivals = conn.execute('''SELECT
            count(DISTINCT telegram_id) FILTER(WHERE channel='bot') AS bot,
            count(DISTINCT telegram_id) FILTER(WHERE channel='app') AS app,
            count(DISTINCT telegram_id) FILTER(WHERE is_returning) AS returning
            FROM campaign_arrivals WHERE campaign_code=%(code)s
            AND created_at >= %(start)s AND created_at < %(end)s
            AND NOT(telegram_id=ANY(%(excluded)s::bigint[]))''', args).fetchone()
        cohort = conn.execute('''SELECT count(*) AS acquired,
            count(*) FILTER(WHERE EXISTS(SELECT 1 FROM notification_enablements e WHERE e.user_id=u.id
                AND e.kind='daily' AND e.first_enabled_at >= u.created_at
                AND e.first_enabled_at >= a.first_seen_at AND e.first_enabled_at < %(end)s)) AS daily_enabled,
            count(*) FILTER(WHERE EXISTS(SELECT 1 FROM notification_enablements e WHERE e.user_id=u.id
                AND e.kind='conditional' AND e.first_enabled_at >= u.created_at
                AND e.first_enabled_at >= a.first_seen_at AND e.first_enabled_at < %(end)s)) AS conditional_enabled
            FROM users u JOIN acquisition_sources a ON a.telegram_id=u.telegram_id
            WHERE a.campaign_code=%(code)s AND u.created_at >= %(start)s AND u.created_at < %(end)s
            AND NOT(u.telegram_id=ANY(%(excluded)s::bigint[]))''', args).fetchone()
        result.append(dict(code=row['code'], **cohort, returning=arrivals['returning'],
                           arrivals=dict(bot=arrivals['bot'], app=arrivals['app'])))
    organic = conn.execute('''SELECT count(*) AS n FROM users u
        LEFT JOIN acquisition_sources a ON a.telegram_id=u.telegram_id
        WHERE a.campaign_code IS NULL AND u.created_at >= %(start)s AND u.created_at < %(end)s
        AND NOT(u.telegram_id=ANY(%(excluded)s::bigint[]))''', args).fetchone()['n']
    began = conn.execute('SELECT campaign_metrics_started_at FROM analytics_settings').fetchone()['campaign_metrics_started_at']
    return dict(items=result, next_offset=offset+20 if len(rows)>20 else None,
                organic_acquired=organic, campaign_metrics_started_at=began)
