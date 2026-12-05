from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta
import pytest
from sqlalchemy import select,func
from app.models import Announcement,AdminSecurityEvent,Audit,AdminSession
from app.tests.test_owner_auth import owner,signed_in,header
from app.time import utcnow

BASE='/api/v1/owner/operations/announcements'
@pytest.fixture(autouse=True)
def operations(client):client.app.state.settings.owner_operations_enabled=True

def publish(client,auth,**overrides):
    return client.post(BASE,headers=header(auth),json={'content':'合成公告 <script>alert(1)</script>','reason':'合成发布原因完整','confirm_exposure':True,'client_request_id':'a'*32,**overrides})

def command(client,auth,row,**overrides):
    return client.post(BASE+f"/{row['id']}/actions",headers=header(auth),json={'expected_revision':row['revision'],'reason':'合成调整原因完整','confirm_exposure':True,'action':'disable',**overrides})

def listing(client,auth):
    response=client.get(BASE,headers=header(auth));assert response.status_code==200,response.text
    return response.json()['data']['items']

def test_publish_edit_disable_enable_public_receipts_and_no_user_actor(client,owner):
    auth=signed_in(client);created=publish(client,auth);assert created.status_code==200,created.text
    row=listing(client,auth)[0];assert row['revision']==1 and row['is_active']
    public=client.get('/api/v1/announcements');assert public.headers['cache-control']=='no-store'
    assert public.json()['data'][0]['content']==row['content']
    for action,extra in [('edit',{'content':'修改后的公开公告'}),('disable',{}),('enable',{})]:
        response=command(client,auth,row,action=action,**extra);assert response.status_code==200,response.text
        updated=listing(client,auth)[0];assert updated['revision']==row['revision']+1;row=updated
        public=client.get('/api/v1/announcements').json()['data']
        assert bool(public)==row['is_active']
        if public:assert public[0]['content']==row['content']
    with client.app.state.session_factory() as db:
        assert db.get(Announcement,row['id']).created_by is None
        events=db.scalars(select(AdminSecurityEvent).where(AdminSecurityEvent.action.like('owner.announcement.%'))).all();assert len(events)==4
        for event in events:
            audit=db.get(Audit,event.audit_log_id);assert event.principal_id==owner and audit.actor_id is None

def test_create_replay_after_edit_disable_does_not_republish_or_duplicate(client,owner):
    auth=signed_in(client);first=publish(client,auth).json()['data'];row=listing(client,auth)[0]
    assert command(client,auth,row).status_code==200
    again=publish(client,auth);assert again.status_code==200
    assert again.json()['data']['receipt_id']==first['receipt_id'] and again.json()['data']['result']['replayed'] is True
    assert len(listing(client,auth))==1 and client.get('/api/v1/announcements').json()['data']==[]
    assert publish(client,auth,content='改变的请求正文').status_code==409
    with client.app.state.session_factory() as db:
        assert db.scalar(select(func.count()).select_from(AdminSecurityEvent).where(AdminSecurityEvent.action=='owner.announcement.create'))==1

def test_stale_revision_noop_and_shape_rejected_without_changes(client,owner):
    auth=signed_in(client);publish(client,auth);row=listing(client,auth)[0]
    assert command(client,auth,row,action='edit',content='新正文').status_code==200
    assert command(client,auth,row).status_code==409
    row=listing(client,auth)[0]
    assert command(client,auth,row,action='edit',content=row['content']).status_code==400
    assert command(client,auth,row,content='夹带修改').status_code==400
    assert command(client,auth,row,confirm_exposure=False).status_code==400
    assert command(client,auth,row,action='delete').status_code==400
    assert listing(client,auth)[0]==row

@pytest.mark.parametrize('overrides',[{'confirm_exposure':False},{'confirm_exposure':'true'},{'content':'   '},{'reason':'短'},{'client_request_id':'bad'},{'created_by':1}])
def test_publish_validation(client,owner,overrides):
    auth=signed_in(client);response=publish(client,auth,**overrides);assert response.status_code in (400,422)
    assert listing(client,auth)==[]

def test_requires_recent_owner_mfa_and_flag(client,owner):
    assert client.get(BASE).status_code==401
    auth=signed_in(client)
    with client.app.state.session_factory() as db:
        for row in db.scalars(select(AdminSession)).all():
            row.created_at=utcnow()-timedelta(minutes=8);row.mfa_at=utcnow()-timedelta(minutes=6)
        db.commit()
    assert publish(client,auth).status_code==403 and listing(client,auth)==[]
    client.app.state.settings.owner_operations_enabled=False
    assert client.get(BASE,headers=header(auth)).status_code==404

def test_two_identical_commands_share_one_record_and_receipt(client,owner):
    auth=signed_in(client)
    with ThreadPoolExecutor(max_workers=2) as pool:
        results=list(pool.map(lambda _:publish(client,auth),range(2)))
    assert all(r.status_code==200 for r in results),[r.text for r in results]
    assert results[0].json()['data']['receipt_id']==results[1].json()['data']['receipt_id']
    assert len(listing(client,auth))==1
