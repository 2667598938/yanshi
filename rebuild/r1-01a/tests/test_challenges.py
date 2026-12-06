import sys
from pathlib import Path
from datetime import datetime,timezone,timedelta
import pytest
from psycopg.errors import LockNotAvailable
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from backend.security import Secrets,SyntheticDelivery
from backend.challenges import Challenges,Rejected
from backend.database import transaction

@pytest.fixture
def service():
    # Dedicated synthetic database only. Each test rolls fixture data back via truncation.
    with transaction() as c:
        c.execute('TRUNCATE principals,legal_documents,auth_registration_policy_guard,preauth_issue_receipts,auth_rate_attempts,auth_target_guards,purpose_tickets,registration_intents,verification_deliveries,verification_challenges,auth_providers,auth_provider_versions,legal_acceptances,domain_outbox,command_receipts CASCADE')
        c.execute("INSERT INTO auth_registration_policy_guard(id,current_policy_version,active_legal_set_version,active_legal_ids,registration_open) VALUES('00000000-0000-0000-0000-000000000001',1,1,'[]',true)")
        p=c.execute("INSERT INTO auth_providers(provider_key,protocol,namespace,status) VALUES('email_otp','synthetic','synthetic','active') RETURNING id").fetchone()['id']
        c.execute("INSERT INTO auth_provider_versions(provider_id,version,config,readiness) VALUES(%s,1,'{}','test_ready')",(p,))
        c.execute('UPDATE auth_providers SET active_version=1 WHERE id=%s',(p,))
        for key in ['email_password','phone_otp','phone_password','wechat','qq','douyin','google','microsoft','apple','github','weibo','passkey']:
            c.execute("INSERT INTO auth_providers(provider_key,protocol,namespace,status) VALUES(%s,'synthetic','synthetic','disabled')",(key,))
        password_provider=c.execute("SELECT id FROM auth_providers WHERE provider_key='email_password'").fetchone()['id']
        c.execute("INSERT INTO auth_provider_versions(provider_id,version,config,readiness) VALUES(%s,1,'{}','test_ready')",(password_provider,))
        c.execute("UPDATE auth_providers SET status='active',active_version=1 WHERE id=%s",(password_provider,))
    now=[datetime.now(timezone.utc)]; inbox={}
    adapter=SyntheticDelivery('synthetic',lambda cid,target,code:inbox.update({cid:code}))
    app=Challenges(Secrets('synthetic'),adapter,lambda:now[0])
    return app,now,inbox

def issue(app,key='one'):
    return app.issue({'purpose':'registration','channel':'email','target':'Student@example.invalid'},key)

def test_issue_idempotent_and_verify(service):
    app,now,inbox=service;r=issue(app);assert r['state']=='delivered';assert issue(app)==r
    ticket=app.verify(r['challenge_id'],inbox[r['challenge_id']]);assert len(ticket['verification_ticket'])==43
    with pytest.raises(Rejected):app.verify(r['challenge_id'],inbox[r['challenge_id']])
    with transaction() as c:
        assert c.execute("SELECT count(*) n FROM auth_rate_attempts WHERE kind='issue'").fetchone()['n']==1
        assert c.execute('SELECT count(*) n FROM purpose_tickets').fetchone()['n']==1

def test_failure_budget_commits(service):
    app,now,inbox=service;r=issue(app);wrong='000000' if inbox[r['challenge_id']]!='000000' else '111111'
    for _ in range(5):
        with pytest.raises(Rejected):app.verify(r['challenge_id'],wrong)
    with transaction() as c:
        row=c.execute('SELECT attempts,status FROM verification_challenges WHERE id=%s',(r['challenge_id'],)).fetchone();assert row=={'attempts':5,'status':'locked'}
        assert c.execute("SELECT count(*) n FROM auth_rate_attempts WHERE kind='wrong'").fetchone()['n']==5
    with pytest.raises(Rejected):app.verify(r['challenge_id'],inbox[r['challenge_id']])

def test_resend_and_old_lineage(service):
    app,now,inbox=service;old=issue(app);now[0]+=timedelta(seconds=59)
    with pytest.raises(Rejected) as e:issue(app,'two')
    assert e.value.status==429
    now[0]+=timedelta(seconds=1);new=issue(app,'two');assert new['challenge_id']!=old['challenge_id']
    with pytest.raises(Rejected):app.verify(old['challenge_id'],inbox[old['challenge_id']])

def test_expiry_boundary(service):
    app, _, inbox = service
    challenge_id = issue(app)['challenge_id']

    def snapshot():
        with transaction() as connection:
            challenge = connection.execute(
                """SELECT expires_at, status, attempts, verified_at
                   FROM verification_challenges WHERE id=%s""",
                (challenge_id,),
            ).fetchone()
            ticket_count = connection.execute(
                'SELECT count(*) AS n FROM purpose_tickets WHERE challenge_id=%s',
                (challenge_id,),
            ).fetchone()['n']
        return challenge, ticket_count

    before, tickets_before = snapshot()
    assert before['status'] == 'issued'
    assert before['verified_at'] is None
    assert tickets_before == 0
    clock_read = False

    def clock_at_expiry():
        nonlocal clock_read
        # A second connection must see the verifier's row lock when it reads the clock.
        with pytest.raises(LockNotAvailable), transaction() as observer:
            observer.execute(
                'SELECT id FROM verification_challenges WHERE id=%s FOR UPDATE NOWAIT',
                (challenge_id,),
            )
        clock_read = True
        return before['expires_at']

    app.clock = clock_at_expiry
    with pytest.raises(Rejected) as rejected:
        app.verify(challenge_id, inbox[challenge_id])
    assert (rejected.value.status, rejected.value.code) == (410, 'PROOF_EXPIRED')
    assert clock_read
    assert snapshot() == (before, 0)

def synchronize_database_connections(monkeypatch):
    """Stop both workers inside distinct PostgreSQL transactions before the first lock."""
    from contextlib import contextmanager
    from threading import Barrier, Lock, local
    from backend import challenges as module
    original = module.transaction
    barrier, guard, worker = Barrier(2), Lock(), local()
    pids = set()

    @contextmanager
    def traced():
        with original() as connection:
            if not getattr(worker, 'seen', False):
                worker.seen = True
                pid = connection.execute('SELECT pg_backend_pid() AS pid').fetchone()['pid']
                with guard:
                    pids.add(pid)
                barrier.wait(timeout=8)
            yield connection

    monkeypatch.setattr(module, 'transaction', traced)
    return pids

def test_concurrent_issue_single_reservation(service,monkeypatch,record_property):
    from concurrent.futures import ThreadPoolExecutor
    pids = synchronize_database_connections(monkeypatch)
    app,now,inbox=service
    def run():return issue(app)
    with ThreadPoolExecutor(max_workers=2) as pool:
        futures=[pool.submit(run) for _ in range(2)];results=[f.result(timeout=15) for f in futures]
    assert len(pids) == 2
    record_property('postgres_backend_pids', ','.join(map(str, sorted(pids))))
    assert results[0]['challenge_id']==results[1]['challenge_id']
    with transaction() as c:
        assert c.execute('SELECT count(*) n FROM verification_challenges').fetchone()['n']==1
        assert c.execute("SELECT count(*) n FROM auth_rate_attempts WHERE kind='issue'").fetchone()['n']==1
        assert c.execute('SELECT count(*) n FROM verification_deliveries').fetchone()['n']==1

def test_concurrent_verify_single_secret(service,monkeypatch,record_property):
    from concurrent.futures import ThreadPoolExecutor
    app,now,inbox=service;r=issue(app)
    pids = synchronize_database_connections(monkeypatch)
    def run():
        try:return app.verify(r['challenge_id'],inbox[r['challenge_id']])
        except Rejected as error:return error.code
    with ThreadPoolExecutor(max_workers=2) as pool:
        futures=[pool.submit(run) for _ in range(2)];results=[f.result(timeout=15) for f in futures]
    assert len(pids) == 2
    record_property('postgres_backend_pids', ','.join(map(str, sorted(pids))))
    assert sum(isinstance(r,dict) for r in results)==1
    with transaction() as c:assert c.execute('SELECT count(*) n FROM purpose_tickets').fetchone()['n']==1

def test_delivery_unknown_not_resent(service):
    app,now,inbox=service;calls=[]
    def unknown(*args):calls.append(1);raise RuntimeError('synthetic interruption')
    app.adapter.receiver=unknown
    first=issue(app);assert first['state']=='delivery_unknown'
    assert issue(app)==first
    assert len(calls)==1

def test_hourly_and_daily_budget(service):
    app,now,inbox=service
    for i in range(5):issue(app,str(i));now[0]+=timedelta(seconds=60)
    with pytest.raises(Rejected) as error:issue(app,'sixth')
    assert error.value.status==429
    now[0]+=timedelta(hours=1)
    for i in range(5):issue(app,'later-'+str(i));now[0]+=timedelta(seconds=60)
    now[0]+=timedelta(hours=1)
    with pytest.raises(Rejected) as error:issue(app,'eleventh')
    assert error.value.status==429
    with transaction() as c:assert c.execute("SELECT count(*) n FROM auth_rate_attempts WHERE kind='issue'").fetchone()['n']==10

def test_budget_survives_challenge_replacement(service):
    app,now,inbox=service;old=issue(app)
    for _ in range(3):
        wrong='000000' if inbox[old['challenge_id']]!='000000' else '111111'
        with pytest.raises(Rejected):app.verify(old['challenge_id'],wrong)
    now[0]+=timedelta(seconds=60);new=issue(app,'new')
    for _ in range(2):
        wrong='000000' if inbox[new['challenge_id']]!='000000' else '111111'
        with pytest.raises(Rejected):app.verify(new['challenge_id'],wrong)
    with pytest.raises(Rejected) as error:app.verify(new['challenge_id'],inbox[new['challenge_id']])
    assert error.value.status==429

def test_scope_isolation_and_invalid_payload(service):
    app,now,inbox=service;first=issue(app)
    other=app.issue({'purpose':'registration','channel':'email','target':'other@example.invalid'},'one')
    assert first['challenge_id']!=other['challenge_id']
    with pytest.raises(Rejected) as error:app.issue({'purpose':'registration','channel':'email','target':'not an email'},'bad')
    assert error.value.status==422
    with pytest.raises(Rejected) as error:app.issue({'purpose':'login','channel':'email','target':'Student@example.invalid'},'login')
    assert error.value.status==503

def test_just_before_expiry_and_no_account(service):
    app,now,inbox=service;r=issue(app);now[0]+=timedelta(seconds=299,milliseconds=999)
    token=app.verify(r['challenge_id'],inbox[r['challenge_id']]);assert token['expires_at']==r['expires_at']
    with transaction() as c:assert c.execute('SELECT count(*) n FROM accounts').fetchone()['n']==0

def test_tampered_policy_rejected(service):
    app,now,inbox=service;r=issue(app)
    with transaction() as c:c.execute('UPDATE verification_challenges SET policy_version=2 WHERE id=%s',(r['challenge_id'],))
    with pytest.raises(Rejected):app.verify(r['challenge_id'],inbox[r['challenge_id']])
    with transaction() as c:assert c.execute('SELECT count(*) n FROM purpose_tickets').fetchone()['n']==0

def test_hour_window_exact_release(service):
    app,now,inbox=service;start=now[0]
    for i in range(5):now[0]=start+timedelta(seconds=i*60);issue(app,str(i))
    now[0]=start+timedelta(hours=1)
    assert issue(app,'boundary')['state']=='delivered'
