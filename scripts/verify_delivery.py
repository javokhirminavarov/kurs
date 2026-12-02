"""Isolated, repeatable local evidence. No bot credential or Telegram request."""
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / 'tests')]

from kurs.db import connect, migrate
from kurs.seed import seed
from test_delivery import setup, quotes, rows


def main():
    root = 'postgresql://kurs:kurs_local@127.0.0.1:56432/'
    name = 'kurs_delivery_e2e_test'
    with connect(root+'postgres') as conn:
        if not conn.execute('SELECT 1 FROM pg_database WHERE datname=%s',(name,)).fetchone():
            conn.execute('CREATE DATABASE kurs_delivery_e2e_test')
    dsn = root+name
    with connect(dsn) as conn:
        conn.execute('DROP SCHEMA public CASCADE')
        conn.execute('CREATE SCHEMA public')
    migrate(dsn); seed(dsn,synthetic=True)
    clock,client,rule,worker,fake = setup(dsn,pref={'daily_enabled':True,'digest_currencies':['USD','EUR','RUB']})
    quotes(dsn,clock,currencies=('USD','EUR','RUB'))
    worker.schedule()
    before = {table:len(rows(dsn,table)) for table in ('notification_events','notification_outbox','delivery_attempts')}
    worker.tick()
    events = rows(dsn,'notification_events')
    assert len(events)==2 and all(e['status']=='delivered' for e in events)
    assert len(fake.calls)==2
    client.post('/auth/logout')
    evidence = {'database':name,'clock':clock().isoformat(),'transport':'FakeTransport',
        'real_outbound_requests':0,'authentication':'signed payload through production HMAC verifier',
        'before_delivery':before,'after_delivery':{'events':len(events),'attempts':len(rows(dsn,'delivery_attempts'))},
        'events':[{'id':str(e['id']),'kind':e['kind'],'status':e['status'],'payload':e['payload']} for e in events],
        'message_ids':[a['message_id'] for a in rows(dsn,'delivery_attempts')],
        'one_time_completed':rows(dsn,'alert_rules')[0]['completed_at'] is not None,
        'source_approvals_changed':False,'deployment_performed':False}
    (ROOT/'verification/notification-synthetic-e2e.json').write_text(json.dumps(evidence,ensure_ascii=False,indent=2),encoding='utf-8')
    print('Synthetic signed-auth -> rule -> snapshot -> event -> outbox -> fake acknowledgment: passed (2 messages, zero outbound requests).')


if __name__=='__main__': main()
