"""Run with python -m kurs.worker. PostgreSQL is the only queue and scheduler."""
import argparse
import json
import logging
import os
import signal
import threading
import time
from datetime import datetime, timedelta, timezone
from uuid import uuid4
from zoneinfo import ZoneInfo

from psycopg.conninfo import conninfo_to_dict

from .config import database_url
from .db import connect, jb, require_schema, SchemaNotReady
from .domain import instant, utcnow
from .evaluation import (digest_payload, evaluate, preference_fingerprint, snapshot_for,
                         threshold_payload, comparison, matches, publication_ready)
from .messaging import DeliveryConfig
from .transport import FakeTransport, SendResult, TelegramTransport

LOG = logging.getLogger('kurs.worker')


def wait_for_schema(dsn, stop, timeout=120, interval=5):
    """Bounded read-only startup gate; the API pre-deploy owns migrations."""
    deadline = time.monotonic() + timeout
    while not stop.is_set():
        try:
            version = require_schema(dsn)
            LOG.info('schema_ready migration=%s', version)
            return True
        except SchemaNotReady:
            remaining = deadline - time.monotonic()
            if remaining <= 0:
                LOG.error('schema_wait_timeout: API migration must succeed before worker startup')
                return False
            LOG.warning('schema_not_ready retry_in_seconds=%s', min(interval, remaining))
            stop.wait(min(interval, remaining))
    return False


def cancel(conn, event_id, reason):
    conn.execute("UPDATE notification_events SET status='cancelled',reason=%s WHERE id=%s AND status='pending'", (reason,event_id))
    conn.execute("UPDATE notification_outbox SET status='cancelled',last_reason=%s WHERE id=%s AND status IN ('pending','retry','claimed')", (reason,event_id))
    # Cancellation never silently re-arms a saved rule, including preview latches.


def enqueue(conn, *, user_id, kind, key, payload, now, expiry, mode, available=None,
            rule=None, local_date=None, fingerprint=None, skip=None, support_reply_id=None):
    eid = uuid4()
    row = conn.execute('''INSERT INTO notification_events
        (id,user_id,kind,logical_key,rule_id,rule_version,local_date,preference_fingerprint,
         data_mode,payload,created_at,expires_at,status,reason,support_reply_id)
        VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s) ON CONFLICT DO NOTHING RETURNING id''',
        (eid,user_id,kind,key,rule['id'] if rule else None,rule['evaluation_version'] if rule else None,
         local_date,fingerprint,mode,jb(payload),now,expiry,'skipped' if skip else 'pending',skip,support_reply_id)).fetchone()
    if not row and kind == 'digest' and not skip:
        # An explicit preference edit may schedule a never-attempted skipped
        # digest today. Reuse its unique row and retain the skip evidence.
        # Canceled previews, real attempts and uncertainty never qualify.
        row = conn.execute('''UPDATE notification_events e SET status='pending',reason=NULL,
            payload=%s::jsonb || jsonb_build_object('previous_skip',
                jsonb_build_object('reason',e.reason,'created_at',e.created_at)),
            created_at=%s,expires_at=%s,preference_fingerprint=%s
            WHERE e.user_id=%s AND e.kind='digest' AND e.local_date=%s
              AND e.status='skipped' AND e.data_mode=%s
              AND e.reason IN ('catchup_window_passed','no_eligible_commercial_quotes','fresh_publication_unavailable')
              AND e.preference_fingerprint IS DISTINCT FROM %s
              AND NOT EXISTS (SELECT 1 FROM notification_outbox o WHERE o.id=e.id)
              AND NOT EXISTS (SELECT 1 FROM delivery_attempts a WHERE a.event_id=e.id)
            RETURNING e.id''', (jb(payload),now,expiry,fingerprint,user_id,local_date,mode,fingerprint)).fetchone()
    if row and not skip:
        conn.execute("INSERT INTO notification_outbox(id,status,available_at) VALUES (%s,'pending',%s)", (row['id'],available or now))
    return row


class Worker:
    def __init__(self, dsn=None, config=None, transport=None, *, clock=utcnow, data_mode='public'):
        self.dsn = dsn or database_url()
        self.config = config or DeliveryConfig.from_env()
        self.clock, self.id, self.started = clock, uuid4(), clock()
        if data_mode not in ('public','synthetic'):
            raise ValueError('Research snapshots cannot generate notifications')
        if data_mode == 'synthetic' and (not isinstance(transport, FakeTransport)
                or not conninfo_to_dict(self.dsn).get('dbname','').endswith('_test')):
            raise ValueError('Synthetic delivery requires an isolated _test database and FakeTransport')
        self.data_mode, self.transport = data_mode, transport
        if self.config.mode == 'live' and transport is None:
            self.transport = TelegramTransport(os.getenv('KURS_TELEGRAM_BOT_TOKEN', ''))

    def heartbeat(self, status='running', error=None):
        with connect(self.dsn) as conn:
            conn.execute('''INSERT INTO worker_heartbeats(id,started_at,heartbeat_at,status,delivery_mode,last_error)
                VALUES (%s,%s,%s,%s,%s,%s) ON CONFLICT(id) DO UPDATE SET heartbeat_at=excluded.heartbeat_at,
                status=excluded.status,last_error=excluded.last_error''',
                (self.id,self.started,self.clock(),status,self.config.mode,error))

    def recover(self):
        now = self.clock()
        with connect(self.dsn) as conn, conn.transaction():
            rows = conn.execute("SELECT * FROM notification_outbox WHERE status IN ('claimed','sending') AND lease_until <= %s FOR UPDATE SKIP LOCKED", (now,)).fetchall()
            for row in rows:
                if row['status'] == 'claimed':
                    conn.execute("UPDATE notification_outbox SET status='pending',claim_token=NULL,lease_until=NULL WHERE id=%s", (row['id'],))
                else:
                    conn.execute("UPDATE notification_outbox SET status='uncertain',last_reason='worker_lost_after_send_intent' WHERE id=%s", (row['id'],))
                    conn.execute("UPDATE notification_events SET status='uncertain',reason='worker_lost_after_send_intent' WHERE id=%s", (row['id'],))
                    conn.execute("UPDATE delivery_attempts SET outcome='uncertain',reason='worker_lost_after_send_intent',finished_at=%s WHERE event_id=%s AND outcome='sending'", (now,row['id']))

    def schedule(self):
        require_schema(self.dsn)
        now, c = self.clock(), self.config
        # Disabled transport must not consume digest dates or latch new rules.
        # Existing durable events are still suppressed/recovered by tick().
        if c.mode == 'disabled':
            return
        with connect(self.dsn) as conn, conn.transaction():
            if not conn.execute('SELECT pg_try_advisory_xact_lock(700006) AS acquired').fetchone()['acquired']:
                return
            snap = snapshot_for(conn, self.dsn, self.data_mode)
            if not publication_ready(snap, now, self.data_mode):
                snap = None
            # No historical crossing replay. Only the current published snapshot is evaluated.
            prefs = conn.execute('SELECT * FROM notification_preferences ORDER BY user_id FOR UPDATE').fetchall()
            for p in prefs:
                rules = conn.execute('SELECT * FROM alert_rules WHERE user_id=%s AND NOT paused AND completed_at IS NULL ORDER BY id FOR UPDATE', (p['user_id'],)).fetchall()
                for r in rules:
                    state, offer, evidence = evaluate(r, snap, now, self.data_mode)
                    outstanding = conn.execute("SELECT 1 FROM notification_events WHERE rule_id=%s AND rule_version=%s AND (status IN ('pending','uncertain') OR (status='failed' AND NOT %s))", (r['id'],r['evaluation_version'],r['recurring'])).fetchone()
                    baseline = r['baseline_required'] or not p['conditional_enabled']
                    armed = r['armed']
                    if state == 'false' and not outstanding:
                        armed = True
                    elif state == 'true' and baseline:
                        armed = False
                    elif state == 'true' and armed and not outstanding and (not r['evidence'] or
                            instant(offer['checked_at']) > max(instant(at) for at in r['evidence'].values())):
                        expiry = min(instant(offer['expires_at']), now + timedelta(seconds=c.max_event_age))
                        available = max(now, r['last_event_at'] + timedelta(seconds=c.cooldown_seconds)) if r['last_event_at'] else now
                        event = enqueue(conn, user_id=p['user_id'], kind='threshold',
                            key=f"threshold:{r['id']}:{r['evaluation_version']}:{uuid4()}",
                            payload=threshold_payload(r,offer,snap,c,self.data_mode),now=now,expiry=expiry,
                            mode=self.data_mode, available=available, rule=r)
                        if event:
                            armed = False
                            conn.execute('UPDATE alert_rules SET last_event_at=%s WHERE id=%s', (now,r['id']))
                    conn.execute('UPDATE alert_rules SET armed=%s,evidence=%s,baseline_required=%s WHERE id=%s',
                        (armed,jb(evidence),baseline and state == 'unknown',r['id']))
                if not p['daily_enabled']:
                    continue
                local = now.astimezone(ZoneInfo(p['timezone']))
                # Earliest fold on fall-back; nonexistent wall times normalize forward in spring.
                due = datetime.combine(local.date(),p['delivery_time'],tzinfo=ZoneInfo(p['timezone'])).astimezone(timezone.utc)
                age = (now - due).total_seconds()
                if age < 0:
                    continue
                payload, expiry = digest_payload(p,snap,now,c,self.data_mode)
                # Leave the date unconsumed while collection/publication is in
                # progress. Retry at the next tick, bounded by today's catch-up.
                if not expiry and age < c.catchup_seconds:
                    continue
                skip = ('fresh_publication_unavailable' if not snap else 'no_eligible_commercial_quotes') if not expiry else None
                if age >= c.catchup_seconds:
                    skip = skip or 'catchup_window_passed'
                enqueue(conn,user_id=p['user_id'],kind='digest',key=f"digest:{p['user_id']}:{local.date()}",
                    payload=payload,now=now,expiry=min(expiry or now, due+timedelta(seconds=c.catchup_seconds),now+timedelta(seconds=c.max_event_age)),
                    mode=self.data_mode,local_date=local.date(),fingerprint=preference_fingerprint(p),skip=skip)

    def claim(self):
        require_schema(self.dsn)
        if self.config.mode == 'disabled':
            return None
        now, token = self.clock(), uuid4()
        with connect(self.dsn) as conn, conn.transaction():
            row = conn.execute("""SELECT id FROM notification_outbox WHERE status IN ('pending','retry')
                AND available_at <= %s ORDER BY available_at,id FOR UPDATE SKIP LOCKED LIMIT 1""", (now,)).fetchone()
            if not row:
                return None
            conn.execute("""UPDATE notification_outbox SET status='claimed',claim_token=%s,worker_id=%s,lease_until=%s
                WHERE id=%s""", (token,self.id,now+timedelta(seconds=self.config.lease_seconds),row['id']))
            return row['id'],token

    def relevant(self, conn, e, now):
        if e['kind'] == 'support_reply':
            if e['expires_at'] <= now:
                return 'event_expired', None
            if e['data_mode'] != 'public' or self.data_mode != 'public':
                return 'data_mode_forbidden', None
            reply = conn.execute('''SELECT 1 FROM support_messages
                WHERE id=%s AND user_id=%s AND from_admin''',
                (e['support_reply_id'], e['user_id'])).fetchone()
            if not reply:
                return 'support_reply_unavailable', None
            # Support is transactional: never consult rate preferences or quotes.
            return self.destination(conn, e['user_id'])
        # Preference/rule/destination locks serialize the final decision against committed edits.
        p = conn.execute('SELECT * FROM notification_preferences WHERE user_id=%s FOR UPDATE', (e['user_id'],)).fetchone()
        if not p or e['expires_at'] <= now:
            return 'event_expired', None
        if e['data_mode'] != self.data_mode or (e['data_mode'] != 'public' and not isinstance(self.transport,FakeTransport)):
            return 'data_mode_forbidden', None
        if e['kind'] == 'threshold':
            r = conn.execute('SELECT * FROM alert_rules WHERE id=%s FOR UPDATE', (e['rule_id'],)).fetchone()
            if not p['conditional_enabled'] or not r or r['paused'] or r['completed_at'] or r['evaluation_version'] != e['rule_version']:
                return 'rule_or_consent_changed', None
        else:
            if not p['daily_enabled'] or e['preference_fingerprint'] != preference_fingerprint(p):
                return 'digest_preferences_changed', None
            if e['local_date'] != now.astimezone(ZoneInfo(p['timezone'])).date():
                return 'local_day_changed', None
        snap = snapshot_for(conn,self.dsn,self.data_mode)
        quotes = [e['payload']['matched_quote'] | {'currency': r['currency'], 'direction': r['direction']}] if e['kind']=='threshold' else e['payload']['quotes']
        for old in quotes:
            offers = comparison(snap,old['currency'],old['direction'],now,self.data_mode)['offers']
            # Do not deliver an obsolete opportunity after a newer quote replaced it.
            if not any(o['observation_id']==old['observation_id'] and o['rate']==old['rate'] for o in offers):
                return 'quote_no_longer_eligible', None
        return self.destination(conn, e['user_id'])

    def destination(self, conn, user_id):
        dest = conn.execute('''SELECT d.* FROM users u JOIN bot_destinations d ON d.telegram_id=u.telegram_id
            WHERE u.id=%s FOR UPDATE OF d''', (user_id,)).fetchone()
        if dest and dest['status'] in ('blocked','unreachable'):
            return 'bot_blocked_or_unreachable', None
        if not dest or dest['status'] != 'available':
            return 'bot_messaging_unavailable', None
        return None, dest['chat_id']

    def suppress(self):
        """Recheck stale/withdrawn jobs even while global delivery is disabled."""
        now = self.clock()
        with connect(self.dsn) as conn:
            ids = conn.execute("SELECT id FROM notification_outbox WHERE status IN ('pending','retry') ORDER BY available_at LIMIT 500").fetchall()
        for row in ids:
            with connect(self.dsn) as conn, conn.transaction():
                e = conn.execute('SELECT * FROM notification_events WHERE id=%s', (row['id'],)).fetchone()
                reason, _ = self.relevant(conn,e,now)
                # Lack of onboarding may be resolved before event expiry.
                if reason and reason != 'bot_messaging_unavailable':
                    cancel(conn,e['id'],reason)

    def prepare(self, claim):
        eid, token = claim
        now = self.clock()
        with connect(self.dsn) as conn, conn.transaction():
            e = conn.execute('SELECT * FROM notification_events WHERE id=%s', (eid,)).fetchone()
            reason, chat = self.relevant(conn,e,now)
            job = conn.execute('SELECT * FROM notification_outbox WHERE id=%s FOR UPDATE', (eid,)).fetchone()
            if job['status'] != 'claimed' or job['claim_token'] != token or job['lease_until'] <= now:
                return None
            if e['kind'] == 'support_reply' and reason == 'bot_messaging_unavailable' and e['status'] == 'pending':
                # Allow Start/permission to arrive without spending a send attempt.
                conn.execute("""UPDATE notification_outbox SET status='retry',last_reason=%s,
                    available_at=%s,claim_token=NULL,lease_until=NULL WHERE id=%s""",
                    (reason, now+timedelta(seconds=60), eid))
                return None
            if e['status'] != 'pending' or reason:
                cancel(conn,eid,reason or 'event_not_pending')
                return None
            if self.config.mode == 'disabled':
                conn.execute("UPDATE notification_outbox SET status='pending',claim_token=NULL WHERE id=%s", (eid,))
                return None
            if self.config.mode == 'dry_run':
                conn.execute("INSERT INTO delivery_attempts(id,event_id,worker_id,started_at,finished_at,outcome,reason) VALUES (%s,%s,%s,%s,%s,'dry_run','no_outbound_request')", (uuid4(),eid,self.id,now,now))
                conn.execute("UPDATE notification_outbox SET status='pending',dry_run_at=%s,available_at=%s,claim_token=NULL WHERE id=%s", (now,now+timedelta(seconds=60),eid))
                return None
            if not self.config.mini_app_url:
                cancel(conn,eid,'mini_app_link_unconfigured')
                return None
            attempt = uuid4()
            conn.execute("INSERT INTO delivery_attempts(id,event_id,worker_id,started_at,outcome) VALUES (%s,%s,%s,%s,'sending')", (attempt,eid,self.id,now))
            conn.execute("UPDATE notification_outbox SET status='sending',attempts=attempts+1,lease_until=%s WHERE id=%s", (now+timedelta(seconds=self.config.lease_seconds),eid))
            destination = conn.execute('SELECT evidence_at,update_id FROM bot_destinations WHERE chat_id=%s', (chat,)).fetchone()
            return dict(event=e,chat_id=chat,attempt_id=attempt,claim_token=token,destination=destination)

    def acknowledge(self, prepared, result):
        now, e = self.clock(), prepared['event']
        with connect(self.dsn) as conn, conn.transaction():
            # Same lock order as edits/evaluation, before the outbox lock.
            conn.execute('SELECT user_id FROM notification_preferences WHERE user_id=%s FOR UPDATE', (e['user_id'],))
            if e['rule_id']:
                conn.execute('SELECT id FROM alert_rules WHERE id=%s FOR UPDATE', (e['rule_id'],))
            job = conn.execute('SELECT * FROM notification_outbox WHERE id=%s FOR UPDATE', (e['id'],)).fetchone()
            if job['claim_token'] != prepared['claim_token'] or job['status'] not in ('sending','uncertain'):
                return
            outcome, reason = result.outcome, result.reason
            if outcome not in ('delivered','retry','failed','uncertain'):
                outcome, reason = 'uncertain','invalid_transport_result'
            if outcome == 'retry' and job['attempts'] >= self.config.max_attempts:
                outcome, reason = 'failed','retry_limit'
            delay = max(result.retry_after or 0, min(300, 2**job['attempts'] * 5))
            conn.execute('''UPDATE delivery_attempts SET outcome=%s,reason=%s,finished_at=%s,message_id=%s,retry_after=%s WHERE id=%s''',
                (outcome,reason,now,result.message_id,result.retry_after,prepared['attempt_id']))
            conn.execute('''UPDATE notification_outbox SET status=%s,last_reason=%s,message_id=%s,available_at=%s,lease_until=NULL WHERE id=%s''',
                (outcome,reason,result.message_id,now+timedelta(seconds=min(delay,2147483647)),e['id']))
            conn.execute('UPDATE notification_events SET status=%s,reason=%s,delivered_at=%s WHERE id=%s',
                ('pending' if outcome=='retry' else outcome,reason,now if outcome=='delivered' else None,e['id']))
            if outcome == 'delivered' and e['kind'] == 'threshold':
                conn.execute('UPDATE alert_rules SET completed_at=%s WHERE id=%s AND evaluation_version=%s AND NOT recurring', (now,e['rule_id'],e['rule_version']))
            if outcome=='failed' and reason in ('blocked','bad_request'):
                # A newer unblock/start received while the HTTP call was in flight
                # must win over this older send failure, even within the same second.
                conn.execute("UPDATE bot_destinations SET status=%s,evidence='delivery_failure',evidence_at=%s,updated_at=%s WHERE chat_id=%s AND evidence_at=%s AND update_id=%s",
                    ('blocked' if reason=='blocked' else 'unreachable',now,now,prepared['chat_id'],
                     prepared['destination']['evidence_at'],prepared['destination']['update_id']))

    def deliver_one(self):
        claim = self.claim()
        if not claim:
            return False
        prepared = self.prepare(claim)
        if prepared:
            # No database transaction spans this network boundary. A process death here
            # leaves send intent durable; recovery marks it uncertain and never resends.
            try:
                payload = prepared['event']['payload']
                options = {k: payload[k] for k in ('parse_mode', 'reply_markup') if k in payload}
                result = self.transport.send(prepared['chat_id'], payload['text'], **options)
            except Exception:
                result = SendResult('uncertain','transport_exception')
            self.acknowledge(prepared,result)
        return True

    def tick(self, stop=None):
        require_schema(self.dsn)
        self.heartbeat()
        self.recover()
        self.suppress()
        self.schedule()
        for _ in range(50):
            if stop and stop.is_set() or not self.deliver_one():
                break
            self.heartbeat()
        self.heartbeat()


def status(dsn=None):
    with connect(dsn) as conn:
        workers = conn.execute("SELECT id,status,delivery_mode,heartbeat_at,last_error,heartbeat_at > now()-interval '90 seconds' AS fresh FROM worker_heartbeats ORDER BY heartbeat_at DESC LIMIT 20").fetchall()
        counts = conn.execute('SELECT status,count(*) AS count FROM notification_outbox GROUP BY status').fetchall()
        reasons = conn.execute("SELECT reason,count(*) AS count FROM notification_events WHERE status IN ('skipped','cancelled','uncertain','failed') GROUP BY reason").fetchall()
    return dict(workers=workers,outbox=counts,reasons=reasons)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--once',action='store_true')
    parser.add_argument('--status',action='store_true')
    args = parser.parse_args()
    if args.status:
        print(json.dumps(status(),default=str)); return
    logging.basicConfig(level=logging.INFO,format='%(levelname)s %(message)s')
    logging.getLogger('httpx').setLevel(logging.WARNING)
    worker, stop = Worker(), threading.Event()
    for sig in (signal.SIGTERM,signal.SIGINT):
        signal.signal(sig,lambda *_: stop.set())
    timeout = int(os.getenv('KURS_SCHEMA_WAIT_SECONDS', '120'))
    if not 0 <= timeout <= 600:
        raise SystemExit('KURS_SCHEMA_WAIT_SECONDS must be between 0 and 600')
    if not wait_for_schema(worker.dsn, stop, timeout=timeout):
        raise SystemExit(1)
    try:
        while not stop.is_set():
            try:
                worker.tick(stop)
            except Exception:
                # Exception text may contain connection strings or request URLs.
                LOG.error('worker_tick_failed')
                try:
                    worker.heartbeat('error','tick_failed')
                except Exception:
                    pass
                if args.once:
                    raise SystemExit(1) from None
            if args.once:
                break
            stop.wait(worker.config.poll_seconds)
    finally:
        worker.heartbeat('stopped')


if __name__ == '__main__':
    main()
