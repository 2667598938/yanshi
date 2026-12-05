import json
import secrets
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta

import jwt
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select, func

from app.config import Settings
from app.main import create_app
from app.models import AdminPrincipal, AdminSession, AdminSecurityEvent, User
from app.services import owner_security as security
from app.services.security import hash_password
from app.services import ai_key
from app.tests.conftest import login
from app.time import utcnow

SECRET='JBSWY3DPEHPK3PXPJBSWY3DPEHPK3PXP'
PASSWORD='IndependentOwner2028'
PATH='/api/v1/owner/auth'


@pytest.fixture
def owner(client):
    settings=client.app.state.settings
    settings.owner_auth_enabled=True
    settings.owner_jwt_secret='owner-jwt-only-'+secrets.token_hex(32)
    settings.owner_mfa_secret='owner-mfa-only-'+secrets.token_hex(32)
    with client.app.state.session_factory() as db:
        # Provision proof is tested separately; keep login fixtures independent of clock boundaries.
        principal=AdminPrincipal(id=secrets.token_hex(16),username='operator',
            password_hash=hash_password(PASSWORD),totp_cipher='',last_totp_counter=-1)
        principal.totp_cipher=ai_key.encrypt(settings.owner_mfa_secret,SECRET,'owner-mfa:'+principal.id)
        db.add(principal);db.commit();pid=principal.id
    return pid


def start(client,username='operator',password=PASSWORD):
    return client.post(PATH+'/login',json={'username':username,'password':password})


def finish(client,code=None):
    return client.post(PATH+'/mfa',json={'code':code or security.totp_code(SECRET,int(time.time()//30))})


def signed_in(client):
    assert start(client).status_code==200
    response=finish(client)
    assert response.status_code==200,response.text
    return response.json()['data']



def member_login(client):
    with client.app.state.session_factory() as db:
        user=User(email='member@test.com',nickname='普通学习账号',role='member',password_hash=hash_password('MemberOwner2028'))
        db.add(user);db.commit()
    return login(client,'member@test.com','MemberOwner2028')

def header(result):return {'Authorization':'Bearer '+result['access_token']}


@pytest.mark.parametrize('counter,expected',[(1,'94287082'),(37037036,'07081804'),(37037037,'14050471'),(41152263,'89005924'),(66666666,'69279037'),(666666666,'65353130')])
def test_totp_rfc6238_sha1_vectors(counter,expected):
    assert security.totp_code('GEZDGNBVGY3TQOJQGEZDGNBVGY3TQOJQ',counter,8)==expected


def test_entry_closed_and_requires_distinct_strong_keys(client):
    assert start(client).status_code==404
    for owner_key,mfa_key,user_key in [('short','x'*48,'z'*48),('x'*48,'x'*48,'z'*48),('x'*48,'y'*48,'x'*48),('x'*48,'y'*48,'y'*48)]:
        with pytest.raises(RuntimeError,match='Owner'):
            create_app(Settings(owner_auth_enabled=True,owner_jwt_secret=owner_key,owner_mfa_secret=mfa_key,jwt_secret=user_key))


def test_password_alone_never_grants_owner_or_user_session(client,owner):
    result=start(client);assert result.status_code==200
    assert result.json()['data']=={'mfa_required':True,'expires_in':120}
    cookie=result.headers['set-cookie'].lower()
    assert 'httponly' in cookie and 'samesite=strict' in cookie and 'path='+PATH+'/mfa' in cookie
    assert 'access_token' not in result.text and 'yanshi_refresh' not in cookie
    assert client.get(PATH+'/me').status_code==401
    assert finish(client,'000000').status_code==401
    assert finish(client).status_code==401
    with client.app.state.session_factory() as db:assert db.scalar(select(func.count()).select_from(AdminSession))==0


def test_independent_owner_mfa_login_audience_and_receipts(client,owner):
    original=member_login(client)
    user_cookie=client.cookies.get('yanshi_refresh')
    result=signed_in(client)
    assert result['principal']=={'id':owner,'username':'operator'}
    assert client.cookies.get('yanshi_refresh')==user_cookie
    claims=jwt.decode(result['access_token'],client.app.state.settings.owner_jwt_secret,algorithms=['HS256'],audience=client.app.state.settings.jwt_audience+':owner')
    assert claims['amr']==['pwd','otp'] and claims['kind']=='owner_access'
    assert client.get(PATH+'/me',headers=header(result)).json()['data']['id']==owner
    assert client.get(PATH+'/me',headers=header(original)).status_code==401
    assert client.get('/api/v1/auth/me',headers=header(result)).status_code==401
    assert client.get('/api/v1/admin/summary',headers=header(result)).status_code in (401,404)
    assert client.get('/api/v1/auth/me',headers=header(original)).status_code==200
    with client.app.state.session_factory() as db:
        row=db.scalar(select(AdminSession));assert row.principal_id==owner
        assert row.token_digest!=claims['jti']
        event=db.get(AdminSecurityEvent,result['receipt_id']);assert event.action=='owner.login'
        assert db.scalar(select(func.count()).select_from(User))==2


def test_replay_of_totp_across_password_challenges_is_rejected(client,owner):
    signed_in(client)
    assert start(client).status_code==200
    assert finish(client).status_code==401
    with client.app.state.session_factory() as db:assert db.scalar(select(func.count()).select_from(AdminSession))==1


@pytest.mark.parametrize('change',['version','disabled','expired','missing'])
def test_password_challenge_cannot_outlive_owner_state(client,owner,change):
    assert start(client).status_code==200
    if change in ('version','disabled'):
        with client.app.state.session_factory() as db:
            row=db.get(AdminPrincipal,owner)
            if change=='version':row.credential_version+=1
            else:row.status='disabled'
            db.commit()
    else:
        ticket=client.cookies.get('yanshi_owner_challenge')
        from app.services.transient import digest
        if change=='expired':client.app.state.transient.set('owner-login:'+digest(ticket),'{}',-1)
        else:client.cookies.delete('yanshi_owner_challenge')
    assert finish(client).status_code==401


def test_stolen_challenge_needs_cookie_and_is_one_use(client,owner):
    start(client)
    with TestClient(client.app) as other:
        assert finish(other).status_code==401
    assert finish(client).status_code==200
    assert finish(client).status_code==401


@pytest.mark.parametrize('change',['disabled','version','revoked','expired','no_mfa','wrong_owner'])
def test_database_authority_checked_on_each_owner_request(client,owner,change):
    result=signed_in(client)
    with client.app.state.session_factory() as db:
        principal=db.get(AdminPrincipal,owner);row=db.scalar(select(AdminSession))
        if change=='disabled':principal.status='disabled'
        elif change=='version':principal.credential_version+=1
        elif change=='revoked':row.revoked_at=utcnow()
        elif change=='expired':row.expires_at=utcnow()-timedelta(seconds=1)
        elif change=='no_mfa':row.mfa_at=utcnow()-timedelta(days=1)
        else:
            other=AdminPrincipal(id='f'*32,username='other-owner',password_hash='x',totp_cipher='x')
            db.add(other);db.flush();row.principal_id=other.id
        db.commit()
    assert client.get(PATH+'/me',headers=header(result)).status_code==401


def test_owner_self_revocation_has_receipt_and_leaves_user_cookie(client,owner):
    user=member_login(client);cookie=client.cookies.get('yanshi_refresh')
    result=signed_in(client)
    listing=client.get(PATH+'/sessions',headers=header(result));assert listing.status_code==200
    items=listing.json()['data']['items'];assert len(items)==1 and items[0]['current']
    revoked=client.post(PATH+'/sessions/'+items[0]['id']+'/revoke',headers=header(result))
    assert revoked.status_code==200 and revoked.json()['data']['current'] is True
    assert client.get(PATH+'/me',headers=header(result)).status_code==401
    assert client.cookies.get('yanshi_refresh')==cookie
    assert client.get('/api/v1/auth/me',headers=header(user)).status_code==200
    with client.app.state.session_factory() as db:
        event=db.get(AdminSecurityEvent,revoked.json()['data']['receipt_id']);assert event.action=='owner.session_revoked'


def test_recent_mfa_and_other_owner_session_boundary(client,owner):
    result=signed_in(client)
    assert client.post(PATH+'/sessions/'+'e'*32+'/revoke',headers=header(result)).status_code==404
    with client.app.state.session_factory() as db:
        row=db.scalar(select(AdminSession));row.created_at=utcnow()-timedelta(seconds=400);row.mfa_at=utcnow()-timedelta(seconds=301);db.commit()
    assert client.post(PATH+'/sessions/'+'e'*32+'/revoke',headers=header(result)).status_code==403


def test_cross_origin_and_rate_limits(client,owner):
    assert client.post(PATH+'/login',json={'username':'operator','password':PASSWORD},headers={'Origin':'https://attacker.invalid'}).status_code==403
    assert client.post(PATH+'/login',json={'username':'operator','password':PASSWORD},headers={'Sec-Fetch-Site':'cross-site'}).status_code==403
    for _ in range(5):assert start(client,password='wrong').status_code==401
    assert start(client).status_code==429


def test_provision_explicit_mfa_no_user_link_or_overwrite(client,owner):
    settings=client.app.state.settings
    with client.app.state.session_factory() as db:
        enrolled=security.provision(db,settings,'new-owner',PASSWORD,SECRET,security.totp_code(SECRET,int(time.time()//30)))
        db.commit()
        assert enrolled.id!=owner and SECRET not in enrolled.totp_cipher
        assert enrolled.last_totp_counter>=0
        with pytest.raises(ValueError,match='已存在'):
            security.provision(db,settings,'new-owner',PASSWORD,SECRET,security.totp_code(SECRET,int(time.time()//30)))
        assert db.scalar(select(func.count()).select_from(User))==1
    with client.app.state.session_factory() as db:
        with pytest.raises(ValueError,match='密码'):security.provision(db,settings,'test','short',SECRET,'000000')
        with pytest.raises(ValueError,match='密钥'):security.provision(db,settings,'test',PASSWORD,'x','000000')
        with pytest.raises(ValueError,match='TOTP 验证失败'):security.provision(db,settings,'test',PASSWORD,SECRET,'000000')


def test_concurrent_mfa_only_one_session(client,owner):
    # Two independently password-verified browsers submit the same TOTP.
    with TestClient(client.app) as other:
        assert start(client).status_code==200 and start(other).status_code==200
        code=security.totp_code(SECRET,int(time.time()//30))
        with ThreadPoolExecutor(2) as pool:
            results=list(pool.map(lambda c:finish(c,code).status_code,[client,other]))
        assert sorted(results)==[200,401]
    with client.app.state.session_factory() as db:assert db.scalar(select(func.count()).select_from(AdminSession))==1


def test_same_named_legacy_admin_does_not_supply_owner_credentials(client,owner):
    with client.app.state.session_factory() as db:
        db.get(AdminPrincipal,owner).username='admin@test.com';db.commit()
    assert start(client,'admin@test.com','Admin2028').status_code==401
    assert start(client,'admin@test.com',PASSWORD).status_code==200
    result=finish(client)
    assert result.status_code==200
    response=client.get(PATH+'/me',headers=header(result.json()['data']))
    assert response.headers['cache-control']=='no-store' and response.headers['referrer-policy']=='no-referrer'
    assert client.post('/api/v1/auth/login',json={'email':'admin@test.com','password':'Admin2028'}).status_code==403


def test_foreign_owner_session_cannot_be_revoked_or_listed(client,owner):
    result=signed_in(client)
    with client.app.state.session_factory() as db:
        other=AdminPrincipal(id='e'*32,username='foreign',password_hash='x',totp_cipher='x')
        db.add(other);db.flush()
        foreign=AdminSession(id='f'*32,principal_id=other.id,token_digest='f'*64,
            credential_version=0,mfa_at=utcnow(),expires_at=utcnow()+timedelta(minutes=20),device_label='foreign-private')
        db.add(foreign);db.commit()
    response=client.get(PATH+'/sessions',headers=header(result))
    assert 'foreign-private' not in response.text
    assert client.post(PATH+'/sessions/'+'f'*32+'/revoke',headers=header(result)).status_code==404
    with client.app.state.session_factory() as db:assert db.get(AdminSession,'f'*32).revoked_at is None


def test_resolved_user_signing_key_cannot_be_reused_for_owner(monkeypatch):
    import app.main as main
    owner_key='owner-signing-'+secrets.token_hex(32)
    monkeypatch.setattr(main,'resolve_secret',lambda settings:owner_key)
    with pytest.raises(RuntimeError,match='不能复用'):
        create_app(Settings(owner_auth_enabled=True,owner_jwt_secret=owner_key,
            owner_mfa_secret='mfa-encryption-'+secrets.token_hex(32),jwt_secret=''))
