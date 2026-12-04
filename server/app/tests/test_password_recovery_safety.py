import json
from concurrent.futures import ThreadPoolExecutor
import threading

from fastapi import Depends, Request
from fastapi.testclient import TestClient
import pytest
from sqlalchemy import event, select
from sqlalchemy.orm import Session

from app.deps import get_current_user, get_db
from app.models import Audit, LearningRecord, LoginSession, User, UserAuth
from app.routers import auth as auth_router
from app.services.security import REFRESH_COOKIE, hash_password, verify_password
from app.tests.conftest import login, read_latest_code


def h(auth):return {'Authorization':'Bearer '+auth['access_token']}


@pytest.fixture
def recovery(client):
    with client.app.state.session_factory() as db:
        ids=[]
        for label in ['recover-a','recover-b']:
            user=User(email=label+'@test.com',nickname=label,role='member',password_hash=hash_password('Original2028'),target_school='fudan',signature='保留资料')
            db.add(user);db.flush();ids.append(user.id)
            db.add(LearningRecord(user_id=user.id,id=label+'-private',body=json.dumps({'id':label+'-private','type':'session','actualSec':300})))
        db.add(UserAuth(user_id=ids[0],provider='github',provider_uid='synthetic-recovery-subject'))
        db.commit()
    a=TestClient(client.app)
    auth_a=login(a,'recover-a@test.com','Original2028')
    auth_b=login(client,'recover-b@test.com','Original2028')
    try:yield ids,a,auth_a,auth_b
    finally:a.close()


def code(client,email='recover-a@test.com'):
    response=client.post('/api/v1/auth/email-code',json={'email':email,'scene':'reset'})
    assert response.status_code==200,response.text
    return read_latest_code(client.app.state.settings.mail_directory)


def reset(client,value,password='Recovered2028',email='recover-a@test.com'):
    return client.post('/api/v1/auth/reset-password',json={'email':email,'code':value,'password':password})


def test_reset_does_not_delete_other_accounts_cookie_or_issue_login_tokens(client,recovery):
    (a,b),other,auth_a,auth_b=recovery
    cookie=client.cookies.get(REFRESH_COOKIE)
    value=code(client)
    response=reset(client,value);assert response.status_code==200
    assert client.cookies.get(REFRESH_COOKIE)==cookie
    assert 'set-cookie' not in response.headers
    assert 'access_token' not in response.text and 'refresh_token' not in response.text
    assert other.get('/api/v1/auth/me',headers=h(auth_a)).status_code==401
    assert other.post('/api/v1/auth/refresh',json={}).status_code==401
    assert client.get('/api/v1/auth/me',headers=h(auth_b)).status_code==200
    assert client.post('/api/v1/auth/refresh',json={}).status_code==200
    with client.app.state.session_factory() as db:
        user=db.get(User,a)
        assert user.token_version==1 and user.target_school=='fudan' and user.signature=='保留资料'
        assert db.get(User,b).token_version==0
        assert db.get(LearningRecord,(a,'recover-a-private')) is not None
        assert db.get(LearningRecord,(b,'recover-b-private')) is not None
        assert db.scalar(select(UserAuth).where(UserAuth.provider_uid=='synthetic-recovery-subject')).user_id==a
        assert all(row.revoked_at is not None for row in db.scalars(select(LoginSession).where(LoginSession.user_id==a)))
    again=login(other,'recover-a@test.com','Recovered2028');assert again['user']['id']==a
    assert reset(client,value).status_code==400


def test_password_change_invalidates_previously_issued_reset_code(client,recovery):
    (a,_),other,auth_a,_=recovery
    value=code(client)
    response=other.put('/api/v1/users/me/password',headers=h(auth_a),json={'old_password':'Original2028','new_password':'Changed2028'})
    assert response.status_code==200,response.text
    response=reset(client,value)
    assert response.status_code==400
    with client.app.state.session_factory() as db:
        assert verify_password('Changed2028',db.get(User,a).password_hash)
        assert db.get(User,a).token_version==1


@pytest.mark.parametrize('stage',['audit','commit'])
def test_failed_reset_rolls_back_code_consumption_password_and_revocations(client,recovery,monkeypatch,stage):
    (a,_),_,auth_a,_=recovery
    value=code(client)
    original=auth_router.audit
    def broken_audit(db,request,action,**kwargs):
        if action=='auth.reset_password':raise RuntimeError('synthetic persistence failure')
        return original(db,request,action,**kwargs)
    def broken_commit(db):
        if any(isinstance(row,Audit) and row.action=='auth.reset_password' for row in db.new):raise RuntimeError('synthetic commit failure')
    if stage=='audit':monkeypatch.setattr(auth_router,'audit',broken_audit)
    else:event.listen(Session,'before_commit',broken_commit)
    try:
        with pytest.raises(RuntimeError,match='synthetic'):reset(client,value)
    finally:
        monkeypatch.setattr(auth_router,'audit',original)
        if stage=='commit':event.remove(Session,'before_commit',broken_commit)
    with client.app.state.session_factory() as db:
        assert verify_password('Original2028',db.get(User,a).password_hash)
        assert db.get(User,a).token_version==0
        assert all(row.revoked_at is None for row in db.scalars(select(LoginSession).where(LoginSession.user_id==a)))
        assert db.scalar(select(Audit).where(Audit.action=='auth.reset_password')) is None
    assert client.get('/api/v1/auth/me',headers=h(auth_a)).status_code==200
    assert reset(client,value).status_code==200


def test_two_password_changes_from_same_old_epoch_cannot_both_succeed(client,recovery):
    (a,_),other,auth_a,_=recovery
    second=TestClient(client.app);auth_second=login(second,'recover-a@test.com','Original2028')
    barrier=threading.Barrier(2)
    def authenticated_before_write(request:Request,db=Depends(get_db)):
        user=get_current_user(request,db)
        barrier.wait(timeout=10)
        return user
    client.app.dependency_overrides[get_current_user]=authenticated_before_write
    try:
        def change(c,proof,password):
            return c.put('/api/v1/users/me/password',headers=h(proof),json={'old_password':'Original2028','new_password':password})
        with ThreadPoolExecutor(max_workers=2) as pool:
            first=pool.submit(change,other,auth_a,'WinnerOne2028')
            next_one=pool.submit(change,second,auth_second,'WinnerTwo2028')
            results=[first.result(),next_one.result()]
    finally:
        client.app.dependency_overrides.pop(get_current_user,None)
        second.close()
    assert sorted(response.status_code for response in results)==[200,401]
    winner='WinnerOne2028' if results[0].status_code==200 else 'WinnerTwo2028'
    with client.app.state.session_factory() as db:
        assert db.get(User,a).token_version==1
        assert verify_password(winner,db.get(User,a).password_hash)
        assert db.get(LearningRecord,(a,'recover-a-private')) is not None


def test_reset_code_cannot_follow_email_to_a_different_platform_user(client,recovery):
    (a,b),_,_,_=recovery
    value=code(client)
    with client.app.state.session_factory() as db:
        db.get(User,a).email='departed-a@test.com';db.flush()
        db.get(User,b).email='recover-a@test.com';db.commit()
    assert reset(client,value).status_code==400
    with client.app.state.session_factory() as db:
        assert all(verify_password('Original2028',db.get(User,uid).password_hash) for uid in (a,b))
        assert all(db.get(User,uid).token_version==0 for uid in (a,b))


def test_reset_rejects_wrong_purpose_context_and_unversioned_legacy_code(client,recovery):
    from app.services.transient import digest
    (a,_),_,_,_=recovery
    store=client.app.state.transient;key='reset-code:'+digest('recover-a@test.com')
    store.set_challenge(key,digest('123456'),{'purpose':'login','version':1,'user_id':a,'token_version':0},300)
    assert reset(client,'123456').status_code==400
    store.set(key,digest('123456'),300)
    assert reset(client,'123456').status_code==400
    with client.app.state.session_factory() as db:assert db.get(User,a).token_version==0


def test_login_code_cannot_be_consumed_as_password_reset(client,recovery):
    (a,_),_,_,_=recovery
    assert client.post('/api/v1/auth/email-code',json={'email':'recover-a@test.com','scene':'login'}).status_code==200
    value=read_latest_code(client.app.state.settings.mail_directory)
    assert reset(client,value).status_code==400
    result=client.post('/api/v1/auth/email-login',json={'email':'recover-a@test.com','code':value,'accepted_terms':True})
    assert result.status_code==200 and result.json()['data']['user']['id']==a


@pytest.mark.parametrize('wrong_count',[4,5])
def test_reset_attempt_budget_survives_error_responses(client,recovery,wrong_count):
    (a,_),_,_,_=recovery
    value=code(client);wrong=str((int(value)+1)%1000000).zfill(6)
    for _ in range(wrong_count):assert reset(client,wrong).status_code==400
    result=reset(client,value)
    assert result.status_code==(200 if wrong_count==4 else 400)
    with client.app.state.session_factory() as db:assert db.get(User,a).token_version==(1 if wrong_count==4 else 0)


def test_resend_replaces_old_code_and_has_a_new_attempt_budget(client,recovery,monkeypatch):
    from app.services.transient import digest
    _,_,_,_=recovery
    old=code(client);wrong=str((int(old)+1)%1000000).zfill(6)
    for _ in range(4):assert reset(client,wrong).status_code==400
    store=client.app.state.transient
    store.consume('email-minute:'+digest('recover-a@test.com'))
    fresh=(int(old)+11)%1000000
    monkeypatch.setattr(auth_router.secrets,'randbelow',lambda *_:fresh)
    new=code(client);assert new==str(fresh).zfill(6)
    assert reset(client,old).status_code==400
    assert reset(client,new).status_code==200


def test_expired_reset_code_changes_no_credentials_or_session_authority(client,recovery):
    import time
    from app.models import TransientState
    from app.services.transient import digest
    (a,_),_,auth_a,_=recovery
    value=code(client)
    with client.app.state.session_factory() as db:
        db.get(TransientState,'reset-code:'+digest('recover-a@test.com')).expires_at=time.time()-1;db.commit()
    assert reset(client,value).status_code==400
    assert client.get('/api/v1/auth/me',headers=h(auth_a)).status_code==200
    with client.app.state.session_factory() as db:assert db.get(User,a).token_version==0


def test_two_consumers_of_same_reset_code_have_one_atomic_result(client,recovery,monkeypatch):
    (a,_),_,_,_=recovery
    value=code(client);barrier=threading.Barrier(2)
    original=auth_router.begin_development_transaction
    def together(db):barrier.wait(timeout=10);return original(db)
    monkeypatch.setattr(auth_router,'begin_development_transaction',together)
    second=TestClient(client.app)
    try:
        with ThreadPoolExecutor(max_workers=2) as pool:
            first=pool.submit(reset,client,value,'FirstReset2028')
            other=pool.submit(reset,second,value,'SecondReset2028')
            responses=[first.result(),other.result()]
    finally:second.close()
    assert sorted(response.status_code for response in responses)==[200,400]
    winner='FirstReset2028' if responses[0].status_code==200 else 'SecondReset2028'
    assert all('set-cookie' not in response.headers for response in responses)
    with client.app.state.session_factory() as db:
        assert db.get(User,a).token_version==1 and verify_password(winner,db.get(User,a).password_hash)
        assert len(db.scalars(select(Audit).where(Audit.action=='auth.reset_password')).all())==1


@pytest.mark.parametrize('second_action',['reset','ban'])
def test_legacy_credential_writers_never_reuse_an_epoch_from_stale_member_reads(client,recovery,monkeypatch,second_action):
    from app.routers import admin as admin_router
    (a,_),_,auth_a,_=recovery
    first=TestClient(client.app);second=TestClient(client.app)
    admin_a=login(first,'admin@test.com','Admin2028');admin_b=login(second,'admin@test.com','Admin2028')
    barrier=threading.Barrier(2);original=admin_router._get_member
    def same_snapshot(db,uid):
        user=original(db,uid);assert user.token_version==0
        barrier.wait(timeout=10);return user
    monkeypatch.setattr(admin_router,'_get_member',same_snapshot)
    try:
        def reset_by_admin():
            return first.post(f'/api/v1/admin/members/{a}/reset-password',headers=h(admin_a),json={'new_password':'LegacyResetOne2028'})
        def other_action():
            if second_action=='reset':return second.post(f'/api/v1/admin/members/{a}/reset-password',headers=h(admin_b),json={'new_password':'LegacyResetTwo2028'})
            return second.put(f'/api/v1/admin/members/{a}',headers=h(admin_b),json={'status':'banned'})
        with ThreadPoolExecutor(max_workers=2) as pool:
            one=pool.submit(reset_by_admin);two=pool.submit(other_action)
            responses=[one.result(),two.result()]
        assert all(response.status_code==200 for response in responses),[response.text for response in responses]
    finally:first.close();second.close()
    with client.app.state.session_factory() as db:
        assert db.get(User,a).token_version==2
        if second_action=='ban':assert db.get(User,a).status=='banned'
        assert all(row.revoked_at is not None for row in db.scalars(select(LoginSession).where(LoginSession.user_id==a)))
        assert db.get(LearningRecord,(a,'recover-a-private')) is not None
    assert client.get('/api/v1/auth/me',headers=h(auth_a)).status_code==401
