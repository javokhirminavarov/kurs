"""Real PostgreSQL, fake Telegram, signed auth, controlled clock; no source approvals."""
from concurrent.futures import ThreadPoolExecutor, ProcessPoolExecutor
from dataclasses import replace
from datetime import datetime, timedelta, timezone
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient

from kurs.api import create_local_app as create_app
from kurs.db import connect, jb
from kurs.domain import quote
from kurs.ingest import ingest, fixture_capture
from kurs.messaging import DeliveryConfig, handle_update
from kurs.snapshots import publish
from kurs.transport import FakeTransport, SendResult, TelegramTransport
from kurs.worker import Worker
from test_accounts import CONFIG, PREF, RULE, create, login

NOW = datetime(2026,12,2,4,0,tzinfo=timezone.utc)
CFG = DeliveryConfig(mode='live',webhook_secret='local-test-secret',bot_username='kurs_test_bot',
                     mini_app_url='https://t.me/kurs_test_bot/app',cooldown_seconds=0)


class Clock:
    def __init__(self): self.now = NOW
    def __call__(self): return self.now
    def advance(self, seconds=1): self.now += timedelta(seconds=seconds)


def rows(dsn, table):
    with connect(dsn) as conn:
        return conn.execute(f'SELECT * FROM {table}').fetchall()


def start(dsn, clock, tid=101, uid=1, blocked=False):
    item = dict(chat={'id':tid,'type':'private'}, **{'from':{'id':tid,'is_bot':False}},date=int(clock().timestamp()))
    if blocked:
        update = {'update_id':uid,'my_chat_member':item | {'new_chat_member':{'status':'kicked'}}}
    else:
        update = {'update_id':uid,'message':item | {'text':'/start notifications'}}
    with connect(dsn) as conn, conn.transaction(): handle_update(conn,update)
    return update


def quotes(dsn, clock, buy='12000', sell='12100', sources=('a','b','c'), currencies=('USD',), **kw):
    for name in sources:
        ingest('synthetic-'+name,str(uuid4()),dsn=dsn,clock=clock,
               synthetic_rows=[quote(currency,buy=buy,sell=sell,**kw) for currency in currencies])
    publish('synthetic',dsn,clock=clock)


def setup(dsn, *, recurring=False, mode='live', rule=None, pref=None):
    clock = Clock()
    client, me = login(dsn)
    p = PREF | {'conditional_enabled':True,'delivery_time':'09:00'} | (pref or {})
    assert client.put('/notifications/preferences',json=p).status_code==200
    saved = create(client, RULE | {'target':'12000','recurring':recurring} | (rule or {})).json()
    start(dsn,clock)
    fake = FakeTransport()
    worker = Worker(dsn,replace(CFG,mode=mode),fake,clock=clock,data_mode='synthetic')
    return clock,client,saved,worker,fake


@pytest.mark.parametrize('direction,operator,target,buy,sell',[
    ('Sotaman','gte','12000','12000','12100'),('Sotaman','lte','12000','12000','12100'),
    ('Sotib olaman','gte','12100','12000','12100'),('Sotib olaman','lte','12100','12000','12100'),
    ('Sotaman','gte','12000.123456789012345678','12000.123456789012345678','12100'),
])
def test_signed_auth_to_synthetic_ack_and_equality(dsn,direction,operator,target,buy,sell):
    clock,client,r,w,fake = setup(dsn,rule=dict(direction=direction,operator=operator,target=target))
    quotes(dsn,clock,buy,sell)
    w.tick(); w.tick()
    events = rows(dsn,'notification_events')
    assert len(events)==1 and events[0]['status']=='delivered'
    payload = events[0]['payload']
    assert payload['matched_quote']['rate']==(buy if direction=='Sotaman' else sell)
    assert payload['snapshot_id'] and payload['observation_time'] and payload['rule_version']==1
    assert len(rows(dsn,'delivery_attempts'))==1 and len(fake.calls)==1
    assert rows(dsn,'alert_rules')[0]['completed_at']==clock()
    assert 'SINTETIK SINOV' in fake.calls[0][1]
    assert client.get('/notifications/preferences').json()['daily_enabled'] is False


def test_recurring_crossing_coverage_loss_unknown_and_recovery(dsn):
    clock,_,_,w,fake = setup(dsn,recurring=True)
    quotes(dsn,clock); w.tick()
    clock.advance(); quotes(dsn,clock,buy='11900',sources=('a','b')); w.tick()
    # c still matching: one logical event. Then c disappears; cannot establish false.
    clock.advance(); quotes(dsn,clock,buy=None,sources=('c',)); w.tick()
    assert not rows(dsn,'alert_rules')[0]['armed']
    clock.advance(); quotes(dsn,clock); w.tick()
    assert len(fake.calls)==1
    clock.advance(); quotes(dsn,clock,buy='11900'); w.tick()
    assert rows(dsn,'alert_rules')[0]['armed']
    clock.advance(); quotes(dsn,clock); w.tick()
    assert len(fake.calls)==2


@pytest.mark.parametrize('change',[{'buy':None},{'buy':'0'},{'buy':'12200','sell':'12100'},
    {'effective_at': NOW+timedelta(days=1)}])
def test_missing_invalid_future_evidence_unknown(dsn,change):
    clock,_,_,w,fake=setup(dsn,recurring=True)
    quotes(dsn,clock); w.tick()
    clock.advance(); quotes(dsn,clock,**change); w.tick()
    assert not rows(dsn,'alert_rules')[0]['armed']
    clock.advance(); quotes(dsn,clock); w.tick()
    assert len(fake.calls)==1


def test_stale_and_future_retrieval_never_match(dsn):
    clock,_,_,w,fake=setup(dsn)
    quotes(dsn,clock); clock.advance(901); w.tick()
    assert not rows(dsn,'notification_events')
    quotes(dsn,lambda: clock()+timedelta(seconds=1)); w.tick()
    assert not fake.calls and not rows(dsn,'notification_events')


@pytest.mark.parametrize('outcome',['pending','failed','uncertain'])
def test_one_time_unconfirmed_never_completes_or_duplicates(dsn,outcome):
    clock,_,_,w,fake=setup(dsn)
    quotes(dsn,clock); w.schedule()
    if outcome != 'pending':
        fake.results=[SendResult(outcome,'test_result')]; w.deliver_one()
    clock.advance(); quotes(dsn,clock,buy='11900'); w.schedule()
    clock.advance(); quotes(dsn,clock); w.schedule()
    assert len(rows(dsn,'notification_events'))==1
    assert rows(dsn,'alert_rules')[0]['completed_at'] is None


@pytest.mark.parametrize('action',['pause','delete','edit','disable'])
def test_pending_invalidated_by_committed_edit(dsn,action):
    clock,client,r,w,fake=setup(dsn)
    quotes(dsn,clock); w.schedule(); claim=w.claim()
    if action=='delete': client.delete('/notifications/rules/'+r['id'])
    elif action=='disable': client.put('/notifications/preferences',json=PREF)
    else:
        body=RULE | {'target':'12000','paused': action=='pause'}
        if action=='edit': body['target']='12001'
        assert client.put('/notifications/rules/'+r['id'],json=body).status_code==200
    assert w.prepare(claim) is None
    assert rows(dsn,'notification_events')[0]['status']=='cancelled'
    assert not fake.calls


def test_same_edit_no_retrigger_and_explicit_resume_new_version(dsn):
    clock,client,r,w,fake=setup(dsn,recurring=True)
    quotes(dsn,clock); w.tick()
    body=RULE | {'target':'12000.0','recurring':True}
    assert client.put('/notifications/rules/'+r['id'],json=body).json()['evaluation_version']==1
    w.tick(); assert len(fake.calls)==1
    client.put('/notifications/rules/'+r['id'],json=body | {'paused':True})
    result=client.put('/notifications/rules/'+r['id'],json=body).json()
    assert result['evaluation_version']==2
    w.tick(); assert len(fake.calls)==2


def test_master_reenable_baseline_no_backlog(dsn):
    clock,client,r,w,fake=setup(dsn,recurring=True)
    quotes(dsn,clock,buy='11900'); w.tick()
    p=PREF | {'delivery_time':'09:00'}
    client.put('/notifications/preferences',json=p)
    clock.advance(); quotes(dsn,clock); w.tick()
    client.put('/notifications/preferences',json=p | {'conditional_enabled':True})
    w.tick(); assert not fake.calls
    clock.advance(); quotes(dsn,clock,buy='11900'); w.tick()
    clock.advance(); quotes(dsn,clock); w.tick(); assert len(fake.calls)==1


def test_selected_bank_only(dsn):
    clock,_,r,w,fake=setup(dsn)
    # Internal synthetic test rule only; public API deliberately rejects synthetic bank IDs.
    with connect(dsn) as conn: conn.execute("UPDATE alert_rules SET bank_id='synthetic-b' WHERE id=%s",(r['id'],))
    quotes(dsn,clock,buy='12000',sources=('a','c'))
    quotes(dsn,clock,buy='11900',sources=('b',)); w.tick(); assert not fake.calls
    clock.advance(); quotes(dsn,clock,sources=('b',)); w.tick()
    assert rows(dsn,'notification_events')[0]['payload']['bank_id']=='synthetic-b'


@pytest.mark.parametrize('daily,conditional',[(False,False),(True,False),(False,True),(True,True)])
def test_independent_preferences_multiple_digest_currencies(dsn,daily,conditional):
    clock,_,_,w,fake=setup(dsn,pref={'daily_enabled':daily,'conditional_enabled':conditional,'digest_currencies':['USD','EUR','RUB']})
    quotes(dsn,clock,currencies=('USD','EUR','RUB')); w.tick()
    kinds=[e['kind'] for e in rows(dsn,'notification_events')]
    assert kinds.count('digest')==int(daily) and kinds.count('threshold')==int(conditional)
    if daily:
        text=next(e['payload']['text'] for e in rows(dsn,'notification_events') if e['kind']=='digest')
        assert all(c in text for c in ('USD','EUR','RUB'))
        assert 'Sotaman:' in text and 'Sotib olaman:' in text and 'CBU' not in text
        assert len(text)<=4096


def test_once_local_date_restart_edits_and_bounded_catchup(dsn):
    clock,client,_,w,fake=setup(dsn,pref={'daily_enabled':True,'conditional_enabled':False})
    quotes(dsn,clock); w.tick()
    client.put('/notifications/preferences',json=PREF | {'daily_enabled':True,'delivery_time':'08:30','timezone':'UTC'})
    other=Worker(dsn,CFG,fake,clock=clock,data_mode='synthetic')
    clock.advance(5*3600); quotes(dsn,clock); other.tick()
    assert len(rows(dsn,'notification_events'))==1
    clock.advance(3*86400+3*3600); quotes(dsn,clock); other.tick()
    events=rows(dsn,'notification_events')
    assert len(events)==2 and events[-1]['reason']=='catchup_window_passed'
    assert len(fake.calls)==1


@pytest.mark.parametrize('zone,at,time',[
    ('America/New_York',datetime(2026,3,8,7,30,tzinfo=timezone.utc),'02:30'),
    ('America/New_York',datetime(2026,11,1,5,30,tzinfo=timezone.utc),'01:30'),
    ('Pacific/Auckland',datetime(2026,12,1,20,0,tzinfo=timezone.utc),'09:00')])
def test_timezone_dst_scheduling(dsn,zone,at,time):
    clock,_,_,w,fake=setup(dsn,pref={'daily_enabled':True,'conditional_enabled':False,'timezone':zone,'delivery_time':time})
    clock.now=at; quotes(dsn,clock); w.tick()
    clock.advance(3600); quotes(dsn,clock); w.tick()
    assert len(rows(dsn,'notification_events'))==1 and len(fake.calls)==1


def test_no_bank_quotes_skip_and_partial_policy(dsn):
    clock,_,_,w,fake=setup(dsn,pref={'daily_enabled':True,'conditional_enabled':False})
    w.tick()
    assert not rows(dsn,'notification_events')
    clock.advance(7200); w.tick()
    assert rows(dsn,'notification_events')[0]['reason']=='fresh_publication_unavailable'
    clock.advance(); quotes(dsn,clock); w.tick(); assert not fake.calls
    clock.now=NOW+timedelta(days=1); quotes(dsn,clock,sell=None,sources=('a',)); w.tick()
    assert len(fake.calls)==1 and 'Sotib olaman: yangi kurs mavjud emas.' in fake.calls[0][1]
    assert 'Qamrov qisman' not in fake.calls[0][1]


def test_summary_waits_for_daily_publication_then_delivers_once(dsn, monkeypatch):
    from kurs.evaluation import publication_ready
    clock,_,_,w,fake=setup(dsn,pref={'daily_enabled':True,'conditional_enabled':False})
    monkeypatch.setattr('kurs.worker.publication_ready', lambda snap,now,mode: publication_ready(snap,now,'public'))
    clock.now=NOW-timedelta(minutes=1)
    quotes(dsn,clock)
    clock.now=NOW
    w.tick(); clock.advance(60); w.tick()
    assert not rows(dsn,'notification_events') and not fake.calls
    clock.advance(8*60); quotes(dsn,clock); w.tick(); w.tick()
    assert len(fake.calls)==1
    assert rows(dsn,'notification_events')[0]['status']=='delivered'


def test_skipped_digest_needs_explicit_edit_and_never_duplicates(dsn):
    clock,client,_,w,fake=setup(dsn,pref={'daily_enabled':True,'conditional_enabled':False})
    clock.advance(3*3600); quotes(dsn,clock); w.tick()
    original=rows(dsn,'notification_events')[0]
    assert original['reason']=='catchup_window_passed'
    w.tick(); assert not fake.calls
    client.put('/notifications/preferences',json=PREF | {'daily_enabled':True,'delivery_time':'12:00'})
    w.tick(); w.tick()
    event=rows(dsn,'notification_events')[0]
    assert event['id']==original['id'] and event['payload']['previous_skip']['reason']=='catchup_window_passed'
    assert len(fake.calls)==1 and len(rows(dsn,'notification_events'))==1
    client.put('/notifications/preferences',json=PREF | {'daily_enabled':True,'delivery_time':'12:01'})
    clock.advance(60); w.tick()
    assert len(fake.calls)==1


def test_disabled_does_not_consume_digest_or_rule(dsn):
    clock,_,_,w,fake=setup(dsn,mode='disabled',pref={'daily_enabled':True})
    quotes(dsn,clock); w.tick(); clock.advance(601); w.tick()
    assert not rows(dsn,'notification_events')
    assert rows(dsn,'alert_rules')[0]['armed']
    w.config=CFG; w.tick()
    assert len(fake.calls)==2


def test_webhook_secret_dedup_ownership_and_blocking(dsn):
    clock=Clock(); app=TestClient(create_app(dsn,CONFIG,CFG))
    update=start(dsn,clock)
    assert app.post('/telegram/webhook',json=update).status_code==403
    headers={'X-Telegram-Bot-Api-Secret-Token':CFG.webhook_secret}
    assert app.post('/telegram/webhook',headers=headers,json=update).json()['outcome']=='duplicate'
    for i,chat in enumerate([{'id':999,'type':'private'},{'id':101,'type':'group'},{'id':101,'type':'channel'}],2):
        bad={'update_id':i,'message':update['message'] | {'chat':chat}}
        assert app.post('/telegram/webhook',headers=headers,json=bad).json()['outcome']=='ignored'
    clock.advance(); start(dsn,clock,uid=10,blocked=True)
    assert rows(dsn,'bot_destinations')[0]['status']=='blocked'
    # Older out-of-order start must not undo a block.
    app.post('/telegram/webhook',headers=headers,json=update | {'update_id':9})
    assert rows(dsn,'bot_destinations')[0]['status']=='blocked'
    clock.advance(); start(dsn,clock,uid=11)
    assert rows(dsn,'bot_destinations')[0]['status']=='available'
    assert not rows(dsn,'notification_preferences')  # Starting the bot creates no subscription.


def test_write_access_and_unblock_updates(dsn):
    clock=Clock(); item=start(dsn,clock)['message']
    with connect(dsn) as conn, conn.transaction():
        assert handle_update(conn,{'update_id':2,'message':{k:v for k,v in item.items() if k!='text'} | {'write_access_allowed':{'from_request':True}}})=='write_access_allowed'
    clock.advance(); start(dsn,clock,uid=3,blocked=True)
    clock.advance()
    with connect(dsn) as conn, conn.transaction():
        handle_update(conn,{'update_id':4,'my_chat_member':item | {'date':int(clock().timestamp()),'new_chat_member':{'status':'member'}}})
    assert rows(dsn,'bot_destinations')[0]['status']=='available'


def test_concurrent_schedulers_claims_and_restart_recovery(dsn):
    clock,_,_,w,fake=setup(dsn,pref={'daily_enabled':True})
    quotes(dsn,clock)
    second=Worker(dsn,CFG,fake,clock=clock,data_mode='synthetic')
    with ThreadPoolExecutor(2) as pool: list(pool.map(lambda x:x.schedule(),[w,second]))
    assert len(rows(dsn,'notification_events'))==2
    with ThreadPoolExecutor(2) as pool: claims=list(pool.map(lambda x:x.claim(),[w,second]))
    assert claims[0][0]!=claims[1][0]
    assert w.claim() is None
    clock.advance(61); second.recover()
    assert all(r['status']=='pending' for r in rows(dsn,'notification_outbox'))
    second.deliver_one(); second.deliver_one()
    assert len(fake.calls)==2


@pytest.mark.parametrize('sent',[False,True])
def test_crash_after_send_intent_never_automatically_retries(dsn,sent):
    clock,_,_,w,fake=setup(dsn)
    quotes(dsn,clock); w.schedule(); prepared=w.prepare(w.claim())
    if sent: fake.send(prepared['chat_id'],prepared['event']['payload']['text'])
    clock.advance(61)
    second=Worker(dsn,CFG,fake,clock=clock,data_mode='synthetic'); second.tick()
    assert rows(dsn,'notification_events')[0]['status']=='uncertain'
    assert rows(dsn,'delivery_attempts')[0]['outcome']=='uncertain'
    assert len(fake.calls)==int(sent) and rows(dsn,'alert_rules')[0]['completed_at'] is None
    # A late positive ack can settle uncertainty, but no second sender was allowed.
    if sent:
        w.acknowledge(prepared,SendResult('delivered',message_id=42))
        second.tick()
        assert rows(dsn,'notification_outbox')[0]['message_id']==42 and len(fake.calls)==1


def test_retry_after_permanent_failure_and_expiry(dsn):
    clock,_,_,w,fake=setup(dsn)
    quotes(dsn,clock); fake.results=[SendResult('retry','rate_limited',retry_after=120),SendResult('failed','blocked')]
    w.tick(); clock.advance(119); w.tick(); assert len(fake.calls)==1
    clock.advance(); w.tick(); assert len(fake.calls)==2
    assert rows(dsn,'bot_destinations')[0]['status']=='blocked'
    assert rows(dsn,'notification_events')[0]['status']=='failed'


@pytest.mark.parametrize('mode',['disabled','dry_run'])
def test_disabled_and_dry_run_zero_requests_no_consumption(dsn,mode):
    clock,_,_,w,fake=setup(dsn,mode=mode)
    quotes(dsn,clock); w.tick()
    assert not fake.calls
    if mode == 'disabled':
        assert not rows(dsn,'notification_events')
        assert rows(dsn,'alert_rules')[0]['armed']
    else:
        assert rows(dsn,'notification_events')[0]['status']=='pending'
    assert rows(dsn,'alert_rules')[0]['completed_at'] is None
    if mode=='dry_run':
        assert rows(dsn,'delivery_attempts')[0]['outcome']=='dry_run'
    clock.advance(61)
    w.config=CFG; w.tick()
    assert len(fake.calls)==1 and rows(dsn,'alert_rules')[0]['completed_at']


def test_obsolete_snapshot_and_max_age_suppress_pending(dsn):
    clock,_,_,w,fake=setup(dsn,mode='dry_run')
    quotes(dsn,clock); w.tick()
    clock.advance(); quotes(dsn,clock,buy='11900'); w.config=CFG; w.tick()
    assert not fake.calls and rows(dsn,'notification_events')[0]['status']=='cancelled'
    clock.advance(); quotes(dsn,clock); w.config=replace(CFG,mode='dry_run'); w.tick()
    clock.advance(601); w.config=CFG; w.tick()
    assert not fake.calls and all(e['status']=='cancelled' for e in rows(dsn,'notification_events'))


def test_research_and_synthetic_cannot_reach_real_transport(dsn):
    clock,_,_,w,fake=setup(dsn)
    quotes(dsn,clock)
    with pytest.raises(ValueError): Worker(dsn,CFG,TelegramTransport('fake'),clock=clock,data_mode='synthetic')
    with pytest.raises(ValueError): Worker(dsn,CFG,fake,clock=clock,data_mode='research')
    ingest('ofb','research',dsn=dsn,capture=fixture_capture('ofb'))
    publish('public',dsn,clock=clock)
    public=Worker(dsn,CFG,fake,clock=clock); public.tick()
    assert not fake.calls and not rows(dsn,'notification_events')
    w.schedule()
    public.deliver_one()
    assert not fake.calls and rows(dsn,'notification_events')[0]['reason']=='data_mode_forbidden'


def test_cooldown_event_is_durable_and_rechecked(dsn):
    clock,_,_,w,fake=setup(dsn,recurring=True)
    w.config=replace(CFG,cooldown_seconds=120)
    quotes(dsn,clock); w.tick()
    clock.advance(); quotes(dsn,clock,buy='11900'); w.tick()
    clock.advance(); quotes(dsn,clock); w.tick()
    assert len(rows(dsn,'notification_events'))==2 and len(fake.calls)==1
    clock.advance(118); w.tick(); assert len(fake.calls)==2


def claim_in_process(dsn):
    return Worker(dsn,CFG,FakeTransport(),clock=lambda:NOW,data_mode='synthetic').claim()


def test_two_separate_processes_claim_once(dsn):
    clock,_,_,w,_=setup(dsn)
    quotes(dsn,clock); w.schedule()
    with ProcessPoolExecutor(2) as pool:
        claims=list(pool.map(claim_in_process,[dsn,dsn]))
    assert sum(c is not None for c in claims)==1


def test_dry_run_expiry_preserves_latch_until_explicit_resume(dsn):
    clock,client,r,w,fake=setup(dsn,mode='dry_run')
    quotes(dsn,clock); w.tick()
    clock.advance(901); w.tick()
    assert not rows(dsn,'alert_rules')[0]['armed']
    assert rows(dsn,'alert_rules')[0]['completed_at'] is None
    clock.advance(); quotes(dsn,clock); w.config=CFG; w.tick()
    assert not fake.calls
    client.put('/notifications/rules/'+r['id'],json=RULE | {'target':'12000','paused':True})
    client.put('/notifications/rules/'+r['id'],json=RULE | {'target':'12000','paused':False})
    w.tick()
    assert len(fake.calls)==1 and rows(dsn,'alert_rules')[0]['completed_at']


def test_policy_revocation_cancels_pending(dsn):
    clock,_,_,w,fake=setup(dsn,mode='dry_run')
    quotes(dsn,clock); w.tick()
    with connect(dsn) as conn, conn.transaction():
        policy=conn.execute("SELECT * FROM source_policies WHERE source_id='synthetic-a'").fetchone()
        changed=conn.execute("INSERT INTO source_policies(source_id,version,decision_reason,rules) VALUES ('synthetic-a','revoked','test withdrawal',%s) RETURNING id",(jb(policy['rules'] | {'distribution':'research_only'}),)).fetchone()
        conn.execute("UPDATE sources SET active_policy_id=%s WHERE id='synthetic-a'",(changed['id'],))
    w.config=CFG; w.tick()
    assert not fake.calls and rows(dsn,'notification_events')[0]['reason']=='quote_no_longer_eligible'


def test_retry_bound_and_worker_status(dsn):
    from kurs.worker import status
    clock,_,_,w,fake=setup(dsn)
    w.config=replace(CFG,max_attempts=2)
    fake.results=[SendResult('retry','connection_not_established')]*2
    quotes(dsn,clock); w.tick(); clock.advance(10); w.tick(); w.tick()
    assert len(fake.calls)==2 and rows(dsn,'notification_events')[0]['reason']=='retry_limit'
    assert status(dsn)['workers'][0]['status']=='running'
    w.heartbeat('stopped'); assert status(dsn)['workers'][0]['status']=='stopped'


def test_enqueue_rollback_and_ack_idempotence(dsn):
    from kurs.worker import enqueue
    clock,_,r,w,fake=setup(dsn)
    with pytest.raises(RuntimeError), connect(dsn) as conn, conn.transaction():
        enqueue(conn,user_id=rows(dsn,'users')[0]['id'],kind='digest',key='rollback',payload={},now=clock(),
            expiry=clock()+timedelta(minutes=10),mode='synthetic',local_date=clock().date())
        raise RuntimeError('simulated crash before commit')
    assert not rows(dsn,'notification_events') and not rows(dsn,'notification_outbox')
    quotes(dsn,clock); w.schedule(); p=w.prepare(w.claim())
    result=fake.send(p['chat_id'],p['event']['payload']['text'])
    w.acknowledge(p,result); w.acknowledge(p,result)
    assert len(rows(dsn,'delivery_attempts'))==1 and len(fake.calls)==1


def test_status_and_blocked_pending(dsn):
    clock,client,_,w,fake=setup(dsn,mode='dry_run')
    assert client.get('/auth/me').json()['delivery']['status']=='not_activated'
    quotes(dsn,clock); w.tick(); clock.advance(); start(dsn,clock,uid=9,blocked=True)
    w.tick()
    assert rows(dsn,'notification_events')[0]['reason']=='bot_blocked_or_unreachable'
    assert client.get('/auth/me').json()['delivery']['status']=='bot_unreachable'


def test_transport_responses_and_plain_text(monkeypatch):
    import httpx
    bodies=[{'ok':True,'result':{'message_id':7}}, {'ok':False,'error_code':429,'parameters':{'retry_after':33}},
            {'ok':False,'error_code':403},{'ok':False,'error_code':500},{'ok':False,'error_code':400},{}]
    calls=[]
    def handler(request):
        import json
        calls.append(json.loads(request.content))
        return httpx.Response(200,json=bodies.pop(0))
    client=httpx.Client(transport=httpx.MockTransport(handler))
    class Context:
        def __enter__(self): return client
        def __exit__(self,*_): pass
    monkeypatch.setattr('kurs.transport.httpx.Client',lambda **kw:Context())
    transport=TelegramTransport('fake-no-network')
    results=[transport.send(101,'<b>& _ [name](link)') for _ in range(6)]
    assert [r.outcome for r in results]==['delivered','retry','failed','retry','failed','uncertain']
    assert results[0].message_id==7 and results[1].retry_after==33
    assert all('parse_mode' not in c and c['text']=='<b>& _ [name](link)' for c in calls)
    client.close()


@pytest.mark.parametrize('exception,outcome',[('ConnectTimeout','retry'),('ReadTimeout','uncertain'),('WriteError','uncertain')])
def test_transport_uncertain_timeout(monkeypatch,exception,outcome):
    import httpx
    class Context:
        def __enter__(self): return self
        def __exit__(self,*_): pass
        def post(self,*a,**kw): raise getattr(httpx,exception)('secret-url-must-not-be-persisted')
    monkeypatch.setattr('kurs.transport.httpx.Client',lambda **kw:Context())
    result=TelegramTransport('fake').send(101,'test')
    assert result.outcome==outcome and 'secret' not in result.reason


def test_hosted_same_origin_retains_cookie_and_csrf(dsn,tmp_path):
    from kurs.hosted import create_hosted_app
    from test_accounts import signed, ORIGIN
    (tmp_path/'index.html').write_text('<html>Kurs</html>')
    client=TestClient(create_hosted_app(tmp_path, dsn=dsn, auth_config=CONFIG))
    assert client.get('/').status_code==200 and client.get('/api/ready').status_code==200
    login=client.post('/api/auth/telegram',json={'init_data':signed()},headers={'Origin':ORIGIN,'X-Kurs-Request':'1'})
    assert login.status_code==200 and 'HttpOnly' in login.headers['set-cookie'] and 'SameSite=strict' in login.headers['set-cookie']
    assert client.get('/api/auth/me').headers['cache-control']=='no-store'
    assert client.put('/api/notifications/preferences',json=PREF).status_code==403


def test_digest_omits_cbu_and_stays_within_telegram_length(dsn):
    from kurs.evaluation import digest_payload, snapshot_for
    from kurs.snapshots import read_snapshot
    clock,_,_,w,_=setup(dsn,pref={'daily_enabled':True})
    currencies=('USD','EUR','RUB','GBP','CHF','JPY','KZT','CNY')
    quotes(dsn,clock,currencies=currencies)
    ingest('cbu','references',dsn=dsn,capture=fixture_capture('cbu'))
    publish('public',dsn,clock=clock)
    with connect(dsn) as conn:
        snap=snapshot_for(conn,dsn,'synthetic')
        # Message-builder-only mixed fixture; never a deliverable production snapshot.
        snap['observations'] += read_snapshot('public',dsn=dsn)['observations']
        p=rows(dsn,'notification_preferences')[0] | {'digest_currencies':list(currencies)}
        body,expiry=digest_payload(p,snap,clock(),CFG,'synthetic')
    assert 'CBU' not in body['text'] and 'http' not in body['text']
    assert body['parse_mode'] == 'HTML'
    assert body['reply_markup']['inline_keyboard'][0][0]['url'] == 'https://t.me/KursXabar_bot?startapp'
    assert len(body['text'])<=4096 and all(q['source_id'].startswith('synthetic-') for q in body['quotes'])


@pytest.mark.parametrize('edit',[{'daily_enabled':False},{'digest_currencies':['EUR']},{'delivery_time':'10:00'}])
def test_pending_digest_preference_changes_do_not_reschedule_same_day(dsn,edit):
    clock,client,_,w,fake=setup(dsn,pref={'daily_enabled':True,'conditional_enabled':False})
    quotes(dsn,clock); w.schedule(); claimed=w.claim()
    body=PREF | {'daily_enabled':True,'delivery_time':'09:00'} | edit
    assert client.put('/notifications/preferences',json=body).status_code==200
    assert w.prepare(claimed) is None
    clock.advance(3600); quotes(dsn,clock); w.tick()
    assert len(rows(dsn,'notification_events'))==1 and not fake.calls


def test_any_bank_not_only_best_rank_and_stop_between_sends(dsn):
    import threading
    clock,_,_,w,fake=setup(dsn,pref={'daily_enabled':True},rule={'operator':'lte','target':'11900'})
    quotes(dsn,clock,sources=('a','c')); quotes(dsn,clock,buy='11900',sources=('b',))
    stop=threading.Event()
    original=fake.send
    def send(chat,text,**options):
        with connect(dsn) as conn:
            assert conn.execute("SELECT count(*) AS n FROM pg_stat_activity WHERE datname=current_database() AND state='idle in transaction'").fetchone()['n']==0
        result=original(chat,text,**options); stop.set(); return result
    fake.send=send
    w.tick(stop)
    assert len(fake.calls)==1 and len(rows(dsn,'notification_events'))==2
    threshold=next(e for e in rows(dsn,'notification_events') if e['kind']=='threshold')
    assert threshold['payload']['bank_id']=='synthetic-b'
    assert sum(o['status']=='pending' for o in rows(dsn,'notification_outbox'))==1


def test_version_edit_after_send_intent_records_ack_without_completing_new_rule(dsn):
    clock,client,r,w,fake=setup(dsn)
    quotes(dsn,clock); w.schedule(); prepared=w.prepare(w.claim())
    result=client.put('/notifications/rules/'+r['id'],json=RULE | {'target':'12001'})
    assert result.json()['evaluation_version']==2
    w.acknowledge(prepared,SendResult('delivered',message_id=55))
    assert rows(dsn,'notification_events')[0]['status']=='delivered'
    assert rows(dsn,'alert_rules')[0]['completed_at'] is None


def test_new_onboarding_wins_over_inflight_block_failure(dsn):
    clock,_,_,w,_=setup(dsn)
    quotes(dsn,clock); w.schedule(); prepared=w.prepare(w.claim())
    # A distinct webhook can arrive in the same Telegram event-time second.
    start(dsn,clock,uid=2)
    w.acknowledge(prepared,SendResult('failed','blocked'))
    assert rows(dsn,'bot_destinations')[0]['status']=='available'
    assert rows(dsn,'notification_events')[0]['status']=='failed'
