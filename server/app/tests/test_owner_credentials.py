from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta
import json
import pytest
from fastapi.testclient import TestClient
from starlette.requests import Request
from sqlalchemy import select,event
from app.models import AdminPrincipal,AdminSession,AdminSecurityEvent,LearningRecord
from app.services import owner_security as security
from app.services.security import verify_password
from app.tests.test_owner_auth import owner,signed_in,header,member_login,start,finish,PASSWORD
from app.tests.test_owner_reauthentication import fresh_code
from app.time import utcnow

NEW='NewIndependentOwner2029'
PATH='/api/v1/owner/auth'


def extra_session(client,principal_id):
    request=Request({'type':'http','app':client.app,'headers':[]})
    with client.app.state.session_factory() as db:
        result=security.issue(request,db,db.get(AdminPrincipal,principal_id));db.commit();return result


def change(client,auth,new=NEW,old=PASSWORD):
    return client.post(PATH+'/password',headers=header(auth),json={'current_password':old,'new_password':new})


def test_password_change_revokes_all_old_tokens_preserves_member_and_no_automatic_login(client,owner):
    member=member_login(client);cookie=client.cookies.get('yanshi_refresh')
    with client.app.state.session_factory() as db:
        db.add(LearningRecord(user_id=member['user']['id'],id='original',body=json.dumps({'id':'original','type':'task','title':'保留原任务'})));db.commit()
    auth=signed_in(client);other=extra_session(client,owner)
    assert client.get(PATH+'/me',headers=header(other)).status_code==200
    response=change(client,auth);assert response.status_code==200,response.text
    assert response.json()['data']['revoked_sessions']==2
    assert 'set-cookie' not in response.headers and 'access_token' not in response.text and NEW not in response.text
    assert client.cookies.get('yanshi_refresh')==cookie
    for token in (auth,other):assert client.get(PATH+'/me',headers=header(token)).status_code==401
    assert client.get('/api/v1/auth/me',headers=header(member)).status_code==200
    with client.app.state.session_factory() as db:
        row=db.get(AdminPrincipal,owner);assert row.credential_version==1 and verify_password(NEW,row.password_hash)
        assert all(s.revoked_at for s in db.scalars(select(AdminSession).where(AdminSession.principal_id==owner)))
        assert db.get(LearningRecord,(member['user']['id'],'original')).body
        assert db.get(AdminSecurityEvent,response.json()['data']['receipt_id']).action=='owner.password_changed'
    assert start(client,password=PASSWORD).status_code==401
    assert start(client,password=NEW).status_code==200
    assert finish(client,fresh_code()).status_code==200


def test_revoke_all_is_explicit_revokes_current_and_keeps_password_and_other_owner(client,owner):
    auth=signed_in(client);other=extra_session(client,owner)
    with client.app.state.session_factory() as db:
        p=db.get(AdminPrincipal,owner);original=p.password_hash
        db.add(AdminPrincipal(id='f'*32,username='unrelated',password_hash=p.password_hash,totp_cipher='synthetic-unused'));db.commit()
    unrelated=extra_session(client,'f'*32)
    response=client.post(PATH+'/sessions/revoke-all',headers=header(auth),json={'password':PASSWORD,'confirm_all':True})
    assert response.status_code==200 and response.json()['data']['revoked_sessions']==2
    for result in (auth,other):assert client.get(PATH+'/me',headers=header(result)).status_code==401
    assert client.get(PATH+'/me',headers=header(unrelated)).status_code==200
    with client.app.state.session_factory() as db:assert db.get(AdminPrincipal,owner).password_hash==original
    assert start(client).status_code==200 and finish(client,fresh_code()).status_code==200


@pytest.mark.parametrize('value',[False,'true',1,None])
def test_revoke_all_requires_strict_explicit_confirmation(client,owner,value):
    auth=signed_in(client)
    response=client.post(PATH+'/sessions/revoke-all',headers=header(auth),json={'password':PASSWORD,'confirm_all':value})
    assert response.status_code==400
    assert client.get(PATH+'/me',headers=header(auth)).status_code==200


@pytest.mark.parametrize('password',['short','密'*25,PASSWORD])
def test_invalid_new_password_does_not_revoke_or_change_state(client,owner,password):
    auth=signed_in(client);assert change(client,auth,new=password).status_code==400
    with client.app.state.session_factory() as db:
        assert db.get(AdminPrincipal,owner).credential_version==0
        assert verify_password(PASSWORD,db.get(AdminPrincipal,owner).password_hash)
    assert client.get(PATH+'/me',headers=header(auth)).status_code==200


def test_wrong_password_and_stale_mfa_fail_without_revoking_sessions(client,owner):
    auth=signed_in(client)
    assert change(client,auth,old='wrong').status_code==403
    with client.app.state.session_factory() as db:
        row=db.scalar(select(AdminSession));row.created_at=utcnow()-timedelta(seconds=400);row.mfa_at=utcnow()-timedelta(seconds=301);db.commit()
    assert change(client,auth).status_code==403
    with client.app.state.session_factory() as db:assert db.get(AdminPrincipal,owner).credential_version==0
    assert client.get(PATH+'/me',headers=header(auth)).status_code==200


@pytest.mark.parametrize('operation',['password','revoke-all'])
def test_security_change_invalidates_pending_password_verified_login(client,owner,operation):
    auth=signed_in(client);assert start(client).status_code==200
    result=change(client,auth) if operation=='password' else client.post(PATH+'/sessions/revoke-all',headers=header(auth),json={'password':PASSWORD,'confirm_all':True})
    assert result.status_code==200
    assert finish(client,fresh_code()).status_code==401


def test_commit_failure_rolls_back_password_epoch_and_revocation(client,owner):
    auth=signed_in(client)
    def fail(connection,cursor,statement,parameters,context,many):
        if 'INSERT INTO admin_security_events' in statement and 'owner.password_changed' in parameters:
            raise RuntimeError('synthetic audit write failure')
    event.listen(client.app.state.engine,'before_cursor_execute',fail)
    try:
        with TestClient(client.app,raise_server_exceptions=False) as failing:
            assert change(failing,auth).status_code==500
    finally:event.remove(client.app.state.engine,'before_cursor_execute',fail)
    with client.app.state.session_factory() as db:
        principal=db.get(AdminPrincipal,owner)
        assert principal.credential_version==0 and verify_password(PASSWORD,principal.password_hash)
        assert db.scalar(select(AdminSession)).revoked_at is None
    assert client.get(PATH+'/me',headers=header(auth)).status_code==200


def test_concurrent_password_changes_only_one_old_version_succeeds(client,owner):
    auth=signed_in(client)
    with ThreadPoolExecutor(2) as pool:results=list(pool.map(lambda _:change(client,auth).status_code,[0,1]))
    assert sorted(results)==[200,401]
    with client.app.state.session_factory() as db:assert db.get(AdminPrincipal,owner).credential_version==1


def test_ordinary_token_cannot_change_owner_credentials_and_failures_are_limited(client,owner):
    member=member_login(client);assert change(client,member).status_code==401
    auth=signed_in(client)
    for _ in range(5):assert change(client,auth,old='wrong').status_code==403
    assert change(client,auth).status_code==429
    assert client.get(PATH+'/me',headers=header(auth)).status_code==200
