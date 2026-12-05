import json
from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select
from app.models import User,UserVerifiedEmail,LearningRecord,Audit
from app.routers import email_verification as route
from app.services.security import hash_password,REFRESH_COOKIE
from app.services.transient import digest
from app.tests.conftest import login,read_latest_code

BASE='/api/v1/auth/email-verification'
PASSWORD='SyntheticMember2028'
def h(auth):return {'Authorization':'Bearer '+auth['access_token']}

@pytest.fixture
def accounts(client):
    client.app.state.settings.mail_console=False
    with client.app.state.session_factory() as db:
        ids=[]
        for name in ['proof-a','proof-b']:
            row=User(email=name+'@example.invalid',nickname=name,password_hash=hash_password(PASSWORD),role='member',target_school='fudan',vip_permanent=True)
            db.add(row);db.flush();ids.append(row.id)
            db.add(LearningRecord(user_id=row.id,id='original',body=json.dumps({'id':'original','type':'session','actualSec':300})))
        db.commit()
    auth=login(client,'proof-a@example.invalid',PASSWORD)
    return ids,auth

def send(client,auth,**body):return client.post(BASE+'/send-code',headers=h(auth),json={'password':PASSWORD,**body})
def verify(client,auth,code):return client.post(BASE+'/confirm',headers=h(auth),json={'code':code})
def read(client,auth):return client.get(BASE,headers=h(auth))
def code(client,auth):
    response=send(client,auth);assert response.status_code==200,response.text
    return read_latest_code(client.app.state.settings.mail_directory)


def test_explicit_proof_keeps_user_learning_password_and_other_account_unchanged(client,accounts):
    (uid,other),auth=accounts
    before=read(client,auth);assert before.status_code==200 and before.headers['cache-control']=='no-store'
    assert before.json()['data']['verified'] is False
    with client.app.state.session_factory() as db:original=db.get(User,uid).password_hash
    value=code(client,auth)
    with client.app.state.session_factory() as db:assert db.get(UserVerifiedEmail,uid) is None
    response=verify(client,auth,value);assert response.status_code==200,response.text
    assert response.json()['data']['verified'] is True and response.headers['cache-control']=='no-store'
    assert read(client,auth).json()['data']['verified'] is True
    assert client.get('/api/v1/auth/me',headers=h(auth)).status_code==200
    assert verify(client,auth,value).status_code==400
    with client.app.state.session_factory() as db:
        proof=db.get(UserVerifiedEmail,uid);assert proof.email=='proof-a@example.invalid' and proof.token_version==0
        user=db.get(User,uid);assert user.password_hash==original and user.token_version==0 and user.target_school=='fudan' and user.vip_permanent
        assert db.get(UserVerifiedEmail,other) is None and db.get(LearningRecord,(uid,'original')) and db.get(LearningRecord,(other,'original'))
        audit=db.scalar(select(Audit).where(Audit.action=='auth.verify_current_email'));assert audit.user_id==uid and audit.actor_id==uid
        assert value not in audit.detail and PASSWORD not in audit.detail and proof.email not in audit.detail


def test_must_have_matching_live_access_and_refresh_and_password(client,accounts):
    (_,auth)=accounts
    assert send(client,auth,password='wrong').status_code==400
    assert send(client,auth,email='other@example.invalid').status_code==400
    assert client.post(BASE+'/send-code',json={'password':PASSWORD}).status_code==401
    other=TestClient(client.app)
    try:
        assert send(other,auth).status_code==401
        second=login(other,'proof-b@example.invalid',PASSWORD)
        assert send(other,auth).status_code==401
        assert client.post(BASE+'/confirm',headers=h(second),json={'code':'123456'}).status_code==401
    finally:other.close()
    assert read(client,auth).json()['data']['verified'] is False


def test_proof_cannot_be_used_in_another_session_or_account(client,accounts):
    (_,auth)=accounts;value=code(client,auth)
    second=TestClient(client.app);other=TestClient(client.app)
    try:
        same=login(second,'proof-a@example.invalid',PASSWORD);different=login(other,'proof-b@example.invalid',PASSWORD)
        assert verify(second,same,value).status_code==400
        assert verify(other,different,value).status_code==400
        assert verify(client,auth,value).status_code==200
    finally:second.close();other.close()


@pytest.mark.parametrize('change',['password','email','revocation','purpose','expiry'])
def test_old_proof_rejected_after_context_changes(client,accounts,change):
    (uid,_),auth=accounts;value=code(client,auth)
    if change in ('password','revocation'):
        with client.app.state.session_factory() as db:db.get(User,uid).token_version+=1;db.commit()
    elif change=='email':
        with client.app.state.session_factory() as db:db.get(User,uid).email='changed@example.invalid';db.commit()
    else:
        from app.models import TransientState
        with client.app.state.session_factory() as db:
            row=db.scalar(select(TransientState).where(TransientState.state_key.like('verified-email-code:%'),~TransientState.state_key.endswith(':attempts')))
            challenge_key=row.state_key
            if change=='expiry':row.expires_at-=3600
            db.commit()
        if change=='purpose':
            store=client.app.state.transient
            payload=json.loads(store.get(challenge_key));payload['context']['purpose']='password-reset'
            store.set_challenge(challenge_key,digest(value),payload['context'],300)
    assert verify(client,auth,value).status_code in (400,401)
    with client.app.state.session_factory() as db:assert db.get(UserVerifiedEmail,uid) is None


def test_wrong_codes_limit_then_require_new_challenge(client,accounts):
    (_,auth)=accounts;value=code(client,auth);wrong='000000' if value!='000000' else '111111'
    for _ in range(5):assert verify(client,auth,wrong).status_code==400
    assert verify(client,auth,value).status_code==400
    assert send(client,auth).status_code==429


def test_atomic_rollback_preserves_challenge_for_retry(client,accounts,monkeypatch):
    (uid,_),auth=accounts;value=code(client,auth);original=route.audit
    def fail(*args,**kwargs):raise RuntimeError('synthetic audit failure')
    monkeypatch.setattr(route,'audit',fail)
    with pytest.raises(RuntimeError,match='synthetic audit'):verify(client,auth,value)
    with client.app.state.session_factory() as db:assert db.get(UserVerifiedEmail,uid) is None
    monkeypatch.setattr(route,'audit',original);assert verify(client,auth,value).status_code==200


def test_concurrent_consumption_has_one_success(client,accounts):
    (_,auth)=accounts;value=code(client,auth)
    with ThreadPoolExecutor(max_workers=2) as pool:results=list(pool.map(lambda _:verify(client,auth,value),range(2)))
    assert sorted(r.status_code for r in results)==[200,400]


def test_delivery_failure_and_legacy_admin_do_not_create_proof(client,accounts,monkeypatch):
    (_,auth)=accounts
    from app.errors import ApiError
    def fail(*args):raise ApiError(502,50201,'邮件暂时无法发送')
    monkeypatch.setattr(route,'deliver',fail);assert send(client,auth).status_code==502
    assert read(client,auth).json()['data']['verified'] is False
    admin=login(client,'admin@test.com','Admin2028');assert send(client,admin).status_code==403


def test_saved_proof_is_only_current_email_not_a_future_address(client,accounts):
    (uid,_),auth=accounts;assert verify(client,auth,code(client,auth)).status_code==200
    with client.app.state.session_factory() as db:db.get(User,uid).email='different@example.invalid';db.commit()
    assert read(client,auth).json()['data']['verified'] is False
