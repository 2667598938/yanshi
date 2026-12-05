import json
import pytest
from datetime import timedelta
from concurrent.futures import ThreadPoolExecutor
from sqlalchemy import select,func
from app.models import User,FeatureRequest,UserFeatureGrant,Resource,Audit,AdminSecurityEvent,AdminSession,LearningRecord
from app.services.security import hash_password
from app.tests.test_owner_auth import owner,signed_in,header
from app.tests.conftest import login
from app.time import utcnow

BASE='/api/v1/owner/operations'


@pytest.fixture(autouse=True)
def operations_enabled(client):
    client.app.state.settings.owner_operations_enabled=True


def facts(client):
    with client.app.state.session_factory() as db:
        user=User(email='operator-member@test.com',nickname='合成学习用户',role='member',password_hash=hash_password('Member2028'))
        db.add(user);db.flush();uid=user.id
        request=FeatureRequest(user_id=uid,feature='materials',reason='需要查看学习资料',status='pending')
        resource=Resource(user_id=uid,title='合成待审核资料',url='https://example.invalid/resource',category='其他',intro='独立验收',review_status='pending',revision=1)
        db.add_all([request,resource,LearningRecord(user_id=uid,id='preserved',body=json.dumps({'id':'preserved','type':'task','title':'保留原任务'}))]);db.commit()
        return uid,request.id,resource.id


def test_legacy_admin_credentials_and_tokens_cannot_bypass_owner_mode(client):
    old=login(client,'admin@test.com','Admin2028')
    client.app.state.settings.owner_auth_enabled=True
    for path in ('/api/v1/admin/work-queue','/api/v1/admin/members','/api/v1/auth/me','/api/v1/posts'):
        assert client.get(path,headers=header(old)).status_code==403
    assert client.post('/api/v1/auth/refresh',json={}).status_code==403
    assert client.post('/api/v1/auth/login',json={'email':'admin@test.com','password':'Admin2028'}).status_code==403


def test_owner_reviews_real_feature_request_and_receipt_points_to_actual_audit(client,owner):
    uid,rid,_=facts(client);auth=signed_in(client)
    assert client.get(BASE+'/work-queue',headers=header(auth)).status_code==200
    assert client.get(BASE+'/requests',headers=header(auth)).json()['data'][0]['id']==rid
    result=client.post(BASE+f'/requests/{rid}/review',headers=header(auth),json={'action':'approve','note':'通过合成验证'})
    assert result.status_code==200,result.text
    receipt_id=result.json()['data']['receipt_id']
    with client.app.state.session_factory() as db:
        receipt=db.get(AdminSecurityEvent,receipt_id);audit=db.get(Audit,receipt.audit_log_id)
        assert receipt.principal_id==owner and receipt.session_id
        assert receipt.action==audit.action=='admin.review_request'
        assert audit.actor_id is None and audit.user_id==uid
        request=db.get(FeatureRequest,rid);assert request.status=='approved' and request.reviewed_by is None
        assert db.scalar(select(UserFeatureGrant).where(UserFeatureGrant.user_id==uid)).revoked_at is None
        assert json.loads(db.get(LearningRecord,(uid,'preserved')).body)['title']=='保留原任务'
    receipts=client.get(BASE+'/receipts',headers=header(auth)).json()['data']['items']
    assert receipts[0]['id']==receipt_id
    again=client.post(BASE+f'/requests/{rid}/review',headers=header(auth),json={'action':'approve'})
    assert again.status_code==400
    with client.app.state.session_factory() as db:
        assert db.scalar(select(func.count()).select_from(AdminSecurityEvent).where(AdminSecurityEvent.audit_log_id.is_not(None)))==1


def test_owner_resource_review_uses_revision_and_preserves_draft_on_rejection(client,owner):
    uid,_,rid=facts(client);auth=signed_in(client)
    assert client.get(BASE+'/resources',headers=header(auth)).json()['data']['items'][0]['id']==rid
    bad=client.post(BASE+f'/resources/{rid}/review',headers=header(auth),json={'action':'reject','note':'','expected_revision':1})
    assert bad.status_code==400
    stale=client.post(BASE+f'/resources/{rid}/review',headers=header(auth),json={'action':'approve','expected_revision':2})
    assert stale.status_code==409
    result=client.post(BASE+f'/resources/{rid}/review',headers=header(auth),json={'action':'approve','expected_revision':1})
    assert result.status_code==200,result.text
    with client.app.state.session_factory() as db:
        row=db.get(Resource,rid);assert row.review_status=='approved' and row.revision==2
        receipt=db.get(AdminSecurityEvent,result.json()['data']['receipt_id'])
        assert receipt.principal_id==owner and db.get(Audit,receipt.audit_log_id).user_id==uid


def test_expired_mfa_rejects_business_mutation_without_losing_request(client,owner):
    _,rid,_=facts(client);auth=signed_in(client)
    with client.app.state.session_factory() as db:
        row=db.scalar(select(AdminSession));row.created_at=utcnow()-timedelta(seconds=500);row.mfa_at=utcnow()-timedelta(seconds=301);db.commit()
    result=client.post(BASE+f'/requests/{rid}/review',headers=header(auth),json={'action':'approve'})
    assert result.status_code==403
    assert client.get(BASE+'/work-queue',headers=header(auth)).status_code==200
    with client.app.state.session_factory() as db:assert db.get(FeatureRequest,rid).status=='pending'


def test_revoked_owner_and_ordinary_member_cannot_access_workflows(client,owner):
    _,rid,_=facts(client);member=login(client,'operator-member@test.com','Member2028')
    assert client.get(BASE+'/work-queue',headers=header(member)).status_code==401
    auth=signed_in(client)
    with client.app.state.session_factory() as db:db.scalar(select(AdminSession)).revoked_at=utcnow();db.commit()
    assert client.post(BASE+f'/requests/{rid}/review',headers=header(auth),json={'action':'approve'}).status_code==401


def test_concurrent_same_request_creates_one_grant_and_owner_receipt(client,owner):
    uid,rid,_=facts(client);auth=signed_in(client)
    def run(_):return client.post(BASE+f'/requests/{rid}/review',headers=header(auth),json={'action':'approve'}).status_code
    with ThreadPoolExecutor(2) as pool:results=list(pool.map(run,[0,1]))
    assert sorted(results)==[200,400]
    with client.app.state.session_factory() as db:
        assert db.scalar(select(func.count()).select_from(UserFeatureGrant).where(UserFeatureGrant.user_id==uid))==1
        assert db.scalar(select(func.count()).select_from(AdminSecurityEvent).where(AdminSecurityEvent.audit_log_id.is_not(None)))==1


def test_business_receipt_and_authority_survive_backup_restore(client,owner,tmp_path):
    from app.services.backup import create_backup,verify_and_restore
    from app.tests.test_session_migration import fingerprints
    from app.main import create_app
    from fastapi.testclient import TestClient
    _,rid,_=facts(client);auth=signed_in(client)
    result=client.post(BASE+f'/requests/{rid}/review',headers=header(auth),json={'action':'approve'})
    assert result.status_code==200
    receipt_id=result.json()['data']['receipt_id']
    settings=client.app.state.settings
    backup=create_backup(settings,tmp_path/'backups');target=tmp_path/'restored'
    verify_and_restore(backup,target)
    source=settings.database_url.removeprefix('sqlite:///')
    assert fingerprints(source)==fingerprints(target/'database.sqlite')
    restored=create_app(settings.model_copy(update={'database_url':'sqlite:///'+str(target/'database.sqlite')}))
    try:
        with TestClient(restored) as check:
            rows=check.get(BASE+'/receipts',headers=header(auth)).json()['data']['items']
            assert rows[0]['id']==receipt_id
            with restored.state.session_factory() as db:
                event=db.get(AdminSecurityEvent,receipt_id)
                assert db.get(Audit,event.audit_log_id).action=='admin.review_request'
                assert db.get(FeatureRequest,rid).status=='approved'
    finally:restored.state.engine.dispose()


def test_operations_configuration_rollback_keeps_owner_gate_and_receipts(client,owner):
    _,rid,_=facts(client);auth=signed_in(client)
    result=client.post(BASE+f'/requests/{rid}/review',headers=header(auth),json={'action':'approve'})
    assert result.status_code==200
    with client.app.state.session_factory() as db:
        before=db.scalar(select(func.count()).select_from(AdminSecurityEvent))
    client.app.state.settings.owner_operations_enabled=False
    assert client.get(BASE+'/work-queue',headers=header(auth)).status_code==404
    assert client.get('/api/v1/owner/auth/me',headers=header(auth)).status_code==200
    assert client.post('/api/v1/auth/login',json={'email':'admin@test.com','password':'Admin2028'}).status_code==403
    member=login(client,'operator-member@test.com','Member2028')
    assert client.get('/api/v1/auth/me',headers=header(member)).status_code==200
    with client.app.state.session_factory() as db:
        assert db.scalar(select(func.count()).select_from(AdminSecurityEvent))==before
        assert db.get(FeatureRequest,rid).status=='approved'
