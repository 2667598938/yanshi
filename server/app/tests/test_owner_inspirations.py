import json
from datetime import timedelta
from concurrent.futures import ThreadPoolExecutor
import pytest
from sqlalchemy import select,func
from PIL import Image
from app.models import User,Inspiration,Attachment,Message,EmailJob,AdminSecurityEvent,Audit,LearningRecord,AdminSession
from app.services.security import hash_password
from app.services.image_storage import ImageStorage
from app.tests.test_owner_auth import owner,signed_in,header
from app.tests.conftest import login
from app.time import utcnow

BASE='/api/v1/owner/operations/inspirations'


@pytest.fixture(autouse=True)
def operations(client):client.app.state.settings.owner_operations_enabled=True


def content(client,picture=False):
    with client.app.state.session_factory() as db:
        author=User(email='inspiration-author@example.invalid',nickname='合成投稿作者',role='member',password_hash=hash_password('Member2028'))
        db.add(author);db.flush();uid=author.id
        key=f'inspiration/{uid}/'+('a'*32)+'.jpg' if picture else ''
        row=Inspiration(user_id=uid,content='合成励志内容，保留原稿',image_key=key,status='pending')
        db.add(row)
        if picture:
            path=ImageStorage(client.app.state.settings).path(key);path.parent.mkdir(parents=True,exist_ok=True)
            Image.new('RGB',(4,4),(100,120,200)).save(path,'JPEG')
            db.add(Attachment(object_key=key,uploader_id=uid,biz_type='inspiration',storage_backend='local',size_bytes=path.stat().st_size))
        db.add(LearningRecord(user_id=uid,id='original-task',body=json.dumps({'id':'original-task','type':'task','title':'原任务'})))
        db.commit();return row.id,uid,key


def listing(client,auth,status='all'):
    result=client.get(BASE,headers=header(auth),params={'status':status});assert result.status_code==200,result.text
    return result.json()['data']['items']


def review(client,auth,row,action='approve',note=''):
    return client.post(BASE+f"/{row['id']}/review",headers=header(auth),json={'action':action,'note':note,'expected_revision':row['revision']})


def test_approval_public_pool_notification_and_takedown_receipts_preserve_original(client,owner):
    iid,uid,_=content(client);auth=signed_in(client);row=listing(client,auth)[0]
    approved=review(client,auth,row);assert approved.status_code==200,approved.text
    assert iid in [x['id'] for x in client.get('/api/v1/inspirations').json()['data']]
    assert iid in [x['id'] for x in client.get('/api/v1/inspirations/bullets').json()['data']]
    current=listing(client,auth)[0]
    removed=client.post(BASE+f'/{iid}/takedown',headers=header(auth),json={'note':'合成下架说明完整','expected_revision':current['revision']})
    assert removed.status_code==200,removed.text
    assert iid not in [x['id'] for x in client.get('/api/v1/inspirations').json()['data']]
    assert iid not in [x['id'] for x in client.get('/api/v1/inspirations/bullets').json()['data']]
    with client.app.state.session_factory() as db:
        stored=db.get(Inspiration,iid);assert stored.content=='合成励志内容，保留原稿' and stored.status=='taken_down'
        assert stored.reviewed_by is None and db.get(LearningRecord,(uid,'original-task'))
        assert db.scalar(select(func.count()).select_from(Message).where(Message.user_id==uid))==2
        for response,action in [(approved,'admin.review_inspiration'),(removed,'admin.takedown_inspiration')]:
            receipt=db.get(AdminSecurityEvent,response.json()['data']['receipt_id'])
            assert receipt.principal_id==owner and db.get(Audit,receipt.audit_log_id).action==action


def test_rejection_reason_and_repeated_callback_cannot_duplicate_notification(client,owner):
    iid,uid,_=content(client);auth=signed_in(client);row=listing(client,auth)[0]
    assert review(client,auth,row,'reject','太短').status_code==400
    assert review(client,auth,row,'reject','合成说明内容完整').status_code==200
    assert review(client,auth,row,'approve').status_code==409
    with client.app.state.session_factory() as db:
        assert db.get(Inspiration,iid).status=='rejected'
        assert db.scalar(select(func.count()).select_from(Message).where(Message.user_id==uid))==1


def test_author_withdrawal_invalidates_owner_snapshot_and_cannot_be_republished(client,owner):
    iid,_,_=content(client);auth=signed_in(client);row=listing(client,auth)[0]
    user=login(client,'inspiration-author@example.invalid','Member2028')
    assert client.post(f'/api/v1/inspirations/{iid}/withdraw',headers=header(user),json={'note':'本人撤回'}).status_code==200
    assert review(client,auth,row).status_code==409
    with client.app.state.session_factory() as db:assert db.get(Inspiration,iid).status=='withdrawn'


def test_concurrent_same_snapshot_only_publishes_and_notifies_once(client,owner):
    _,uid,_=content(client);auth=signed_in(client);row=listing(client,auth)[0]
    with ThreadPoolExecutor(2) as pool:results=list(pool.map(lambda _:review(client,auth,row).status_code,[0,1]))
    assert sorted(results)==[200,409]
    with client.app.state.session_factory() as db:
        assert db.scalar(select(func.count()).select_from(Message).where(Message.user_id==uid))==1
        assert db.scalar(select(func.count()).select_from(AdminSecurityEvent).where(AdminSecurityEvent.action=='admin.review_inspiration'))==1


def test_owner_image_uses_independent_authority_and_private_response(client,owner):
    iid,_,key=content(client,picture=True);auth=signed_in(client)
    response=client.get(BASE+f'/{iid}/image',headers=header(auth))
    assert response.status_code==200 and response.content.startswith(b'\xff\xd8')
    assert response.headers['cache-control']=='private, no-store' and 'location' not in response.headers
    member=login(client,'inspiration-author@example.invalid','Member2028')
    assert client.get(BASE+f'/{iid}/image',headers=header(member)).status_code==401
    assert client.get('/api/v1/attachments/view',headers=header(auth),params={'key':key}).status_code==401


@pytest.mark.parametrize('change',['mistake','ai','other-author','deleted'])
def test_owner_cannot_use_preview_to_read_learning_or_unrelated_images(client,owner,change):
    iid,uid,key=content(client,picture=True);auth=signed_in(client)
    with client.app.state.session_factory() as db:
        attachment=db.scalar(select(Attachment).where(Attachment.object_key==key))
        if change in ('mistake','ai'):attachment.biz_type=change
        elif change=='other-author':attachment.uploader_id=1
        else:attachment.deleted_at=utcnow()
        db.commit()
    assert client.get(BASE+f'/{iid}/image',headers=header(auth)).status_code==404
    row=listing(client,auth)[0];assert review(client,auth,row).status_code==404
    with client.app.state.session_factory() as db:assert db.get(Inspiration,iid).status=='pending'


def test_cloud_preview_proxies_bytes_without_signing_url(client,owner,monkeypatch):
    iid,_,key=content(client,picture=True);auth=signed_in(client)
    with client.app.state.session_factory() as db:db.scalar(select(Attachment).where(Attachment.object_key==key)).storage_backend='qiniu';db.commit()
    monkeypatch.setattr(ImageStorage,'read_private',lambda self,key:b'synthetic-cloud-jpeg')
    response=client.get(BASE+f'/{iid}/image',headers=header(auth))
    assert response.status_code==200 and response.content==b'synthetic-cloud-jpeg' and 'location' not in response.headers


def test_feature_gate_recent_mfa_and_inactive_author_boundaries(client,owner):
    iid,uid,_=content(client);auth=signed_in(client);row=listing(client,auth)[0]
    with client.app.state.session_factory() as db:db.get(User,uid).status='deleted';db.commit()
    assert review(client,auth,row).status_code==400
    with client.app.state.session_factory() as db:
        db.get(User,uid).status='active';session=db.scalar(select(AdminSession));session.created_at=utcnow()-timedelta(seconds=400);session.mfa_at=utcnow()-timedelta(seconds=301);db.commit()
    assert review(client,auth,row).status_code==403
    client.app.state.settings.features=''
    assert client.get(BASE,headers=header(auth)).status_code==403


def test_takedown_cannot_rewrite_a_withdrawn_post(client,owner):
    iid,_,_=content(client);auth=signed_in(client)
    assert review(client,auth,listing(client,auth)[0]).status_code==200
    approved=listing(client,auth)[0];user=login(client,'inspiration-author@example.invalid','Member2028')
    assert client.post(f'/api/v1/inspirations/{iid}/withdraw',headers=header(user),json={}).status_code==200
    result=client.post(BASE+f'/{iid}/takedown',headers=header(auth),json={'note':'合成下架说明完整','expected_revision':approved['revision']})
    assert result.status_code==409
    with client.app.state.session_factory() as db:assert db.get(Inspiration,iid).status=='withdrawn'
