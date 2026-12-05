from datetime import timedelta
from concurrent.futures import ThreadPoolExecutor
import json
import pytest
from sqlalchemy import select
from app.models import User,LearningRecord,AdminSecurityEvent,Audit,AdminSession
from app.services.security import hash_password
from app.tests.test_owner_auth import owner,signed_in,header
from app.tests.conftest import login
from app.time import utcnow

BASE='/api/v1/owner/operations/members'


@pytest.fixture(autouse=True)
def operations(client):client.app.state.settings.owner_operations_enabled=True


def target(client):
    with client.app.state.session_factory() as db:
        user=User(email='target@example.invalid',nickname='合成学习账号',role='member',password_hash=hash_password('Member2028'),vip_permanent=True,target_school='fudan')
        db.add(user);db.flush();uid=user.id
        db.add(LearningRecord(user_id=uid,id='original',body=json.dumps({'id':'original','type':'session','actualSec':300})))
        db.commit()
    auth=login(client,'target@example.invalid','Member2028')
    return uid,auth


def listing(client,auth,q='target'):
    response=client.get(BASE,headers=header(auth),params={'q':q});assert response.status_code==200,response.text
    return response.json()['data']['items']


def action(client,auth,row,kind,confirm=True):
    return client.post(BASE+f"/{row['id']}/actions",headers=header(auth),json={'expected_revision':row['revision'],'action':kind,'reason':'合成账号操作说明完整','confirm_sessions':confirm})


def test_ban_unban_revokes_old_access_refresh_and_preserves_user_facts(client,owner):
    uid,first=target(client);own=signed_in(client)
    with client.app.state.session_factory() as db:
        user=db.get(User,uid);before=(user.password_hash,user.target_school,user.vip_permanent,db.get(LearningRecord,(uid,'original')).body)
    row=listing(client,own)[0];response=action(client,own,row,'ban');assert response.status_code==200,response.text
    assert client.get('/api/v1/auth/me',headers=header(first)).status_code==401
    assert client.post('/api/v1/auth/refresh',json={}).status_code==401
    denied=client.post('/api/v1/auth/login',json={'email':'target@example.invalid','password':'Member2028'})
    assert denied.status_code==403 and denied.json()['detail']=='合成账号操作说明完整'
    assert client.get('/api/v1/owner/auth/me',headers=header(own)).status_code==200
    banned=listing(client,own)[0];assert banned['status']=='banned'
    assert action(client,own,banned,'unban').status_code==200
    assert client.get('/api/v1/auth/me',headers=header(first)).status_code==401
    fresh=login(client,'target@example.invalid','Member2028');assert fresh['user']['id']==uid
    with client.app.state.session_factory() as db:
        user=db.get(User,uid);assert user.token_version==2 and user.status=='active'
        assert before==(user.password_hash,user.target_school,user.vip_permanent,db.get(LearningRecord,(uid,'original')).body)
        receipt=db.get(AdminSecurityEvent,response.json()['data']['receipt_id']);assert receipt.principal_id==owner
        audit=db.get(Audit,receipt.audit_log_id);assert audit.action=='owner.member.ban' and audit.actor_id is None and audit.user_id==uid


def test_revoke_sessions_leaves_status_password_other_accounts_and_owner_usable(client,owner):
    uid,member=target(client);own=signed_in(client)
    response=action(client,own,listing(client,own)[0],'revoke_sessions');assert response.status_code==200
    assert client.get('/api/v1/auth/me',headers=header(member)).status_code==401
    assert client.get('/api/v1/owner/auth/me',headers=header(own)).status_code==200
    assert login(client,'target@example.invalid','Member2028')['user']['id']==uid
    with client.app.state.session_factory() as db:
        assert db.get(User,uid).status=='active' and db.get(User,1).status=='active'
        assert db.get(User,uid).token_version==1


def test_search_masks_contacts_and_never_returns_learning_password_or_tokens(client,owner):
    uid,_=target(client);own=signed_in(client)
    response=client.get(BASE,headers=header(own),params={'q':str(uid)})
    assert response.status_code==200
    for secret in ('target@example.invalid','password_hash','Member2028','token_version','actualSec','fudan'):
        assert secret not in response.text
    assert response.json()['data']['items'][0]['email_hint']=='***@example.invalid'
    assert listing(client,own,q='%')==[]
    assert listing(client,own,q='TARGET@EXAMPLE.INVALID')[0]['id']==uid


@pytest.mark.parametrize('change',['nickname','token_version'])
def test_stale_identity_or_credential_snapshot_rejected(client,owner,change):
    uid,_=target(client);own=signed_in(client);row=listing(client,own)[0]
    with client.app.state.session_factory() as db:
        user=db.get(User,uid)
        if change=='nickname':user.nickname='资料已变更'
        else:user.token_version+=1
        db.commit()
    assert action(client,own,row,'ban').status_code==409
    with client.app.state.session_factory() as db:assert db.get(User,uid).status=='active'


def test_readonly_legacy_admin_and_deleted_accounts_cannot_be_restored_or_changed(client,owner):
    uid,_=target(client);own=signed_in(client)
    admin=listing(client,own,q='admin@test.com')[0];assert not admin['can_manage']
    assert action(client,own,admin,'ban').status_code==403
    with client.app.state.session_factory() as db:db.get(User,uid).status='deleted';db.commit()
    deleted=listing(client,own)[0];assert not deleted['can_manage'] and deleted['nickname']=='已注销账号'
    assert action(client,own,deleted,'unban').status_code==400


@pytest.mark.parametrize('confirmation',[False,'true',1])
def test_explicit_impact_confirmation_required(client,owner,confirmation):
    uid,_=target(client);own=signed_in(client)
    assert action(client,own,listing(client,own)[0],'ban',confirmation).status_code==400
    with client.app.state.session_factory() as db:assert db.get(User,uid).status=='active'


def test_only_allowed_fields_ordinary_identity_and_recent_mfa(client,owner):
    uid,member=target(client);own=signed_in(client);row=listing(client,own)[0]
    assert client.get(BASE,headers=header(member)).status_code==401
    assert client.post(BASE+f'/{uid}/actions',headers=header(own),json={'expected_revision':row['revision'],'action':'ban','reason':'合成原因完整','confirm_sessions':True,'new_password':'not-allowed'}).status_code==400
    with client.app.state.session_factory() as db:
        session=db.scalar(select(AdminSession));session.created_at=utcnow()-timedelta(seconds=400);session.mfa_at=utcnow()-timedelta(seconds=301);db.commit()
    assert action(client,own,row,'ban').status_code==403


def test_concurrent_old_revision_changes_status_once(client,owner):
    uid,_=target(client);own=signed_in(client);row=listing(client,own)[0]
    with ThreadPoolExecutor(2) as pool:results=list(pool.map(lambda _:action(client,own,row,'ban').status_code,[0,1]))
    assert sorted(results)==[200,409]
    with client.app.state.session_factory() as db:assert db.get(User,uid).token_version==1
