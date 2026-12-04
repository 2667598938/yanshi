import json
from datetime import timedelta, timezone

import jwt
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import func, select, update

from app.errors import ApiError
from app.models import Audit, LearningRecord, LoginSession, RefreshToken, TransientState, User
from app.routers import auth as auth_router
from app.services.security import REFRESH_COOKIE, hash_password
from app.tests.conftest import login
from app.time import utcnow


def h(auth): return {'Authorization': 'Bearer '+auth['access_token']}
def claims(auth): return jwt.decode(auth['access_token'], options={'verify_signature': False})
def listing(client,auth): return client.get('/api/v1/auth/sessions',headers=h(auth))
def revoke(client,auth,id,password='Session2028'):
    return client.post('/api/v1/auth/sessions/'+id+'/revoke',headers=h(auth),json={'password':password})


@pytest.fixture
def sessions(client):
    with client.app.state.session_factory() as db:
        ids=[]
        for label in ['session-a','session-b']:
            user=User(email=label+'@test.com',nickname=label,role='member',password_hash=hash_password('Session2028'))
            db.add(user);db.flush();ids.append(user.id)
            db.add(LearningRecord(user_id=user.id,id=label+'-private',body=json.dumps({'id':label+'-private','type':'task','title':label})))
        db.commit()
    first=login(client,'session-a@test.com','Session2028')
    other=TestClient(client.app);foreign=TestClient(client.app)
    other.headers['user-agent']='Mozilla/5.0 (iPhone) AppleWebKit Safari/604.1'
    second=login(other,'session-a@test.com','Session2028')
    third=login(foreign,'session-b@test.com','Session2028')
    try:yield ids,first,other,second,foreign,third
    finally:other.close();foreign.close()


def own_id(client, auth):
    return next(row['id'] for row in listing(client,auth).json()['data']['items'] if row['current'])


def test_real_sessions_are_private_redacted_and_refresh_keeps_identity(client,sessions):
    (a,b),first,other,second,_,third=sessions
    response=listing(client,first);assert response.status_code==200
    data=response.json()['data'];assert data['total']==2 and len(data['items'])==2
    assert data['items'][0]['current'] is True
    assert any(row['label']=='Safari · iPhone' for row in data['items'])
    assert data['legacy_sessions_may_be_unlisted'] is True
    for secret in [first['access_token'],claims(first)['sid'],claims(second)['sid'],claims(third)['sid'],'session_key','token_version']:
        assert secret not in response.text
    original=next(row for row in data['items'] if row['current'])
    refreshed=client.post('/api/v1/auth/refresh',json={});assert refreshed.status_code==200
    newer=refreshed.json()['data'];assert claims(newer)['sid']==claims(first)['sid']
    current=listing(client,newer).json()['data']['items'][0]
    assert current['id']==original['id'] and current['created_at']==original['created_at']
    with client.app.state.session_factory() as db:
        assert db.scalar(select(func.count()).select_from(LoginSession).where(LoginSession.user_id==a))==2
        assert db.scalar(select(func.count()).select_from(LoginSession).where(LoginSession.user_id==b))==1


def test_revoke_one_session_invalidates_access_and_refresh_but_preserves_other_login_and_data(client,sessions):
    (a,b),first,other,second,_,_=sessions
    id=own_id(other,second);cookie=client.cookies.get(REFRESH_COOKIE)
    old_second=second
    rotated=other.post('/api/v1/auth/refresh',json={}).json()['data']
    result=revoke(client,first,id);assert result.status_code==200
    data=result.json()['data'];assert data['revoked'] and not data['current'] and not data['already_revoked']
    assert data['revoked_at'] and client.cookies.get(REFRESH_COOKIE)==cookie
    for proof in [old_second,rotated]: assert other.get('/api/v1/auth/me',headers=h(proof)).status_code==401
    assert other.post('/api/v1/auth/refresh',json={}).status_code==401
    assert client.get('/api/v1/auth/me',headers=h(first)).status_code==200
    again=revoke(client,first,id);assert again.status_code==200 and again.json()['data']['already_revoked']
    with client.app.state.session_factory() as db:
        row=db.get(LoginSession,id)
        marker=db.get(TransientState,'session-revoked:'+claims(second)['sid'])
        assert marker and marker.expires_at>row.expires_at.replace(tzinfo=timezone.utc).timestamp()
        assert db.scalar(select(func.count()).select_from(Audit).where(Audit.action=='auth.session_revoke'))==1
        assert db.get(User,a).token_version==0
        assert db.get(LearningRecord,(a,'session-a-private')) is not None
        assert db.get(LearningRecord,(b,'session-b-private')) is not None
        event=db.scalar(select(Audit).where(Audit.action=='auth.session_revoke'))
        assert event.actor_id==a and event.user_id==a and event.detail==id
    assert listing(client,first).json()['data']['total']==1


def test_current_session_revocation_clears_cookie_without_deleting_account(client,sessions):
    (a,_),first,_,_,_,_=sessions
    id=own_id(client,first)
    response=revoke(client,first,id);assert response.status_code==200 and response.json()['data']['current']
    assert client.cookies.get(REFRESH_COOKIE) is None
    assert client.get('/api/v1/auth/me',headers=h(first)).status_code==401
    again=login(client,'session-a@test.com','Session2028');assert again['user']['id']==a
    assert own_id(client,again)!=id
    with client.app.state.session_factory() as db:assert db.get(LearningRecord,(a,'session-a-private')) is not None


def test_session_revocation_needs_correct_current_password_and_own_target(client,sessions):
    _,first,other,second,foreign,third=sessions
    target=own_id(other,second)
    response=revoke(client,first,target,'DoNotEcho2028');assert response.status_code==400
    assert 'DoNotEcho2028' not in response.text
    assert other.get('/api/v1/auth/me',headers=h(second)).status_code==200
    assert revoke(client,first,own_id(foreign,third)).status_code==404
    assert revoke(client,first,'0'*32).status_code==404
    with client.app.state.session_factory() as db:assert db.scalar(select(func.count()).select_from(Audit).where(Audit.action=='auth.session_revoke'))==0


def test_cross_account_cookie_and_access_cannot_manage_sessions(client,sessions):
    _,first,other,second,_,_=sessions
    target=own_id(other,second)
    login(client,'session-b@test.com','Session2028')
    assert revoke(client,first,target).status_code==401
    assert other.get('/api/v1/auth/me',headers=h(second)).status_code==200


def test_legacy_session_is_registered_on_refresh_without_new_user_or_data_changes(client,sessions):
    (a,_),first,_,_,_,_=sessions
    id=own_id(client,first)
    with client.app.state.session_factory() as db:db.delete(db.get(LoginSession,id));db.commit()
    assert client.get('/api/v1/auth/me',headers=h(first)).status_code==200
    refreshed=client.post('/api/v1/auth/refresh',json={});assert refreshed.status_code==200
    new=refreshed.json()['data'];assert new['user']['id']==a and claims(new)['sid']==claims(first)['sid']
    with client.app.state.session_factory() as db:
        assert db.scalar(select(LoginSession).where(LoginSession.session_key==claims(first)['sid'])) is not None
        assert db.get(LearningRecord,(a,'session-a-private')) is not None


def test_old_refresh_without_sid_upgrades_once_without_account_recreation(client,sessions):
    (a,_),first,_,_,_,_=sessions
    token=client.cookies.get(REFRESH_COOKIE)
    settings=client.app.state.settings
    payload=jwt.decode(token,client.app.state.secret,algorithms=['HS256'],audience=settings.jwt_audience,issuer=settings.jwt_issuer)
    payload.pop('sid')
    legacy=jwt.encode(payload,client.app.state.secret,algorithm='HS256')
    response=client.post('/api/v1/auth/refresh',json={'refresh_token':legacy})
    assert response.status_code==200 and response.json()['data']['user']['id']==a
    assert claims(response.json()['data'])['sid']!=claims(first)['sid']
    assert client.post('/api/v1/auth/refresh',json={'refresh_token':legacy}).status_code==401


@pytest.mark.parametrize('change',['revoked','expired','owner','version'])
def test_authoritative_session_state_rejects_even_valid_signed_access(client,sessions,change):
    (_,b),first,_,_,_,_=sessions
    id=own_id(client,first)
    with client.app.state.session_factory() as db:
        row=db.get(LoginSession,id)
        if change=='revoked':row.revoked_at=utcnow()
        elif change=='expired':row.expires_at=utcnow()-timedelta(seconds=1)
        elif change=='owner':row.user_id=b
        else:row.token_version+=1
        db.commit()
    assert client.get('/api/v1/auth/me',headers=h(first)).status_code==401
    assert client.post('/api/v1/auth/refresh',json={}).status_code==401


@pytest.mark.parametrize('change',['revoke','password','ban'])
def test_refresh_cannot_resurrect_authority_changed_between_rotation_and_issuance(client,sessions,monkeypatch,change):
    (a,_),first,_,_,_,_=sessions
    original=auth_router.issue_session
    with client.app.state.session_factory() as db:before=db.scalar(select(func.count()).select_from(RefreshToken))
    def changed(request,db,user,response,now=None,**kwargs):
        with client.app.state.session_factory() as second:
            if change=='revoke':
                second.execute(update(LoginSession).where(LoginSession.session_key==claims(first)['sid']).values(revoked_at=utcnow()))
            else:
                actor=second.get(User,a)
                if change=='password':actor.token_version+=1
                else:actor.status='banned'
            second.commit()
        return original(request,db,user,response,now,**kwargs)
    monkeypatch.setattr(auth_router,'issue_session',changed)
    assert client.post('/api/v1/auth/refresh',json={}).status_code==401
    with client.app.state.session_factory() as db:
        assert db.scalar(select(func.count()).select_from(RefreshToken))==before
        assert db.get(LearningRecord,(a,'session-a-private')) is not None


def test_sessions_pagination_and_owner_boundary(client,sessions):
    _,first,_,_,_,_=sessions
    assert listing(client,first).status_code==200
    assert client.get('/api/v1/auth/sessions?page=0',headers=h(first)).status_code==400
    assert client.get('/api/v1/auth/sessions?page=100001',headers=h(first)).status_code==400
    admin=login(client,'admin@test.com','Admin2028')
    assert listing(client,admin).status_code==403
    assert revoke(client,admin,'0'*32,'Admin2028').status_code==403
