import time
from datetime import timedelta
from concurrent.futures import ThreadPoolExecutor
import pytest
from sqlalchemy import select,func
from app.models import AdminPrincipal,AdminSession,AdminSecurityEvent,FeatureRequest
from app.services import owner_security as security
from app.tests.test_owner_auth import owner,signed_in,header,SECRET,PASSWORD,member_login
from app.tests.test_owner_operations import facts,BASE
from app.time import utcnow

PATH='/api/v1/owner/auth/reauthenticate'


def fresh_code():return security.totp_code(SECRET,int(time.time()//30)+1)


def proof(client,auth,password=PASSWORD,code=None,headers=None):
    return client.post(PATH,headers={**header(auth),**(headers or {})},json={'password':password,'code':code or fresh_code()})


def stale(client):
    with client.app.state.session_factory() as db:
        row=db.scalar(select(AdminSession));row.created_at=utcnow()-timedelta(seconds=400);row.mfa_at=utcnow()-timedelta(seconds=301)
        old=(row.id,row.mfa_at,row.expires_at);db.commit();return old


def test_reauthentication_preserves_session_expiry_and_requires_explicit_business_retry(client,owner):
    client.app.state.settings.owner_operations_enabled=True
    _,rid,_=facts(client);auth=signed_in(client);sid,old,expires=stale(client)
    assert client.post(BASE+f'/requests/{rid}/review',headers=header(auth),json={'action':'approve'}).status_code==403
    result=proof(client,auth)
    assert result.status_code==200,result.text
    assert 'set-cookie' not in result.headers and 'access_token' not in result.text
    assert result.json()['data']['session_id']==sid
    with client.app.state.session_factory() as db:
        row=db.get(AdminSession,sid);assert row.mfa_at>old and row.expires_at==expires
        assert db.scalar(select(func.count()).select_from(AdminSession))==1
        assert db.get(FeatureRequest,rid).status=='pending'
        assert db.get(AdminSecurityEvent,result.json()['data']['receipt_id']).action=='owner.reauthenticated'
    assert client.post(BASE+f'/requests/{rid}/review',headers=header(auth),json={'action':'approve'}).status_code==200


def test_wrong_password_does_not_consume_totp_or_clear_valid_owner_session(client,owner):
    auth=signed_in(client);sid,old,_=stale(client);code=fresh_code()
    result=proof(client,auth,password='wrong',code=code)
    assert result.status_code==403
    with client.app.state.session_factory() as db:
        assert db.get(AdminSession,sid).mfa_at==old
    assert client.get('/api/v1/owner/auth/me',headers=header(auth)).status_code==200
    assert proof(client,auth,code=code).status_code==200


def test_login_and_reauth_totp_codes_cannot_be_replayed(client,owner):
    auth=signed_in(client)
    used=security.totp_code(SECRET,int(time.time()//30))
    assert proof(client,auth,code=used).status_code==403
    code=fresh_code();assert proof(client,auth,code=code).status_code==200
    assert proof(client,auth,code=code).status_code==403


@pytest.mark.parametrize('change',['revoked','expired','disabled','version'])
def test_invalid_owner_cannot_regain_access_through_reauth(client,owner,change):
    auth=signed_in(client)
    with client.app.state.session_factory() as db:
        principal=db.get(AdminPrincipal,owner);row=db.scalar(select(AdminSession))
        if change=='revoked':row.revoked_at=utcnow()
        elif change=='expired':row.expires_at=utcnow()-timedelta(seconds=1)
        elif change=='disabled':principal.status='disabled'
        else:principal.credential_version+=1
        db.commit()
    assert proof(client,auth).status_code==401


def test_member_token_and_cross_site_request_refused(client,owner):
    member=member_login(client)
    assert proof(client,member).status_code==401
    auth=signed_in(client)
    assert proof(client,auth,headers={'Origin':'https://foreign.invalid'}).status_code==403


def test_reauth_only_updates_current_session(client,owner):
    auth=signed_in(client);sid,old,_=stale(client)
    with client.app.state.session_factory() as db:
        db.add(AdminSession(id='a'*32,principal_id=owner,token_digest='b'*64,credential_version=0,
            created_at=utcnow()-timedelta(seconds=400),mfa_at=old,expires_at=utcnow()+timedelta(minutes=10),device_label='other'))
        db.commit()
    assert proof(client,auth).status_code==200
    with client.app.state.session_factory() as db:
        assert db.get(AdminSession,'a'*32).mfa_at==old
        assert db.get(AdminSession,sid).mfa_at>old


def test_reauth_rate_limit_preserves_session(client,owner):
    auth=signed_in(client)
    for _ in range(5):assert proof(client,auth,password='wrong').status_code==403
    assert proof(client,auth).status_code==429
    assert client.get('/api/v1/owner/auth/me',headers=header(auth)).status_code==200


def test_concurrent_same_code_only_reauthenticates_once(client,owner):
    auth=signed_in(client);code=fresh_code()
    with ThreadPoolExecutor(2) as pool:
        results=list(pool.map(lambda _:proof(client,auth,code=code).status_code,[0,1]))
    assert sorted(results)==[200,403]
    with client.app.state.session_factory() as db:
        assert db.scalar(select(func.count()).select_from(AdminSecurityEvent).where(AdminSecurityEvent.action=='owner.reauthenticated'))==1
