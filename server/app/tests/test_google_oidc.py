import json
import time
from urllib.parse import parse_qs

import httpx
import jwt
import pytest
from cryptography.hazmat.primitives.asymmetric import rsa
from sqlalchemy import func, select

from app.models import Audit, LearningRecord, RefreshToken, User, UserAuth
from app.services import google_oidc
from app.services.security import hash_password
from app.tests.conftest import login


@pytest.fixture(scope='module')
def signing_keys():
    return [rsa.generate_private_key(public_exponent=65537,key_size=2048) for _ in range(2)]


def public_key(key,kid):
    return {**json.loads(jwt.algorithms.RSAAlgorithm.to_jwk(key.public_key())),'kid':kid,'use':'sig','alg':'RS256'}


@pytest.fixture
def google(client,monkeypatch,signing_keys):
    settings=client.app.state.settings
    settings.auth_channels='email,google';settings.google_client_id='synthetic-google-client';settings.google_client_secret='synthetic-google-secret'
    with client.app.state.session_factory() as db:
        ids=[]
        for name in ['google-a','google-b']:
            user=User(email=name+'@test.com',nickname=name,role='member',password_hash=hash_password('Google2028'))
            db.add(user);db.flush();ids.append(user.id)
            db.add(LearningRecord(user_id=user.id,id=name+'-private',body=json.dumps({'id':name+'-private','type':'session','actualSec':300})))
        db.commit()
    auth=login(client,'google-a@test.com','Google2028')
    fixture={'ids':ids,'auth':auth,'nonce':'','changes':{},'omit':[],'kid':'synthetic-a','sign_key':0,'published':0,'algorithm':'RS256','headers':{},'requests':[],'on_token':None}
    real_client=httpx.AsyncClient
    def handler(request):
        fixture['requests'].append(str(request.url))
        if str(request.url)==google_oidc.TOKEN_URL:
            body=parse_qs(request.content.decode())
            assert body['client_id']==['synthetic-google-client']
            assert body['client_secret']==['synthetic-google-secret']
            assert body['grant_type']==['authorization_code']
            assert len(body['code_verifier'][0])>=43
            assert body['redirect_uri']==[settings.public_origin.rstrip('/')+'/api/v1/auth/oauth/google/callback']
            if fixture['on_token']:fixture['on_token']()
            payload={'iss':'https://accounts.google.com','sub':'opaque-google-user','aud':'synthetic-google-client',
                     'iat':int(time.time())-2,'exp':int(time.time())+300,'nonce':fixture['nonce'],
                     'email':'google-b@test.com','email_verified':True,'name':'合成 Google 身份',**fixture['changes']}
            for name in fixture['omit']:payload.pop(name,None)
            key=signing_keys[fixture['sign_key']] if fixture['algorithm']=='RS256' else 'synthetic-hmac-key-'+'x'*32
            if fixture['algorithm']=='none':key=''
            token=jwt.encode(payload,key,algorithm=fixture['algorithm'],headers={'kid':fixture['kid'],**fixture['headers']})
            fixture['id_token']=token
            return httpx.Response(200,json={'id_token':token,'access_token':'never-persist-upstream-access'})
        if str(request.url)==google_oidc.JWKS_URL:
            index=fixture['published'];kid='synthetic-a' if index==0 else 'synthetic-b'
            return httpx.Response(200,json={'keys':[public_key(signing_keys[index],kid)]},headers={'cache-control':'public, max-age=3600'})
        raise AssertionError('Unexpected or untrusted endpoint: '+str(request.url))
    monkeypatch.setattr(google_oidc.httpx,'AsyncClient',lambda **kwargs:real_client(transport=httpx.MockTransport(handler),**kwargs))
    return fixture


def h(auth):return {'Authorization':'Bearer '+auth['access_token']}


def start(client,fixture,binding=True):
    response=client.post('/api/v1/auth/bindings/google/authorize',headers=h(fixture['auth']),json={'password':'Google2028'}) if binding else client.get('/api/v1/auth/oauth/google/authorize')
    assert response.status_code==200,response.text
    data=response.json()['data'];params=parse_qs(data['url'].split('?',1)[1]);fixture['nonce']=params['nonce'][0]
    assert params['scope']==['openid email profile'] and params['code_challenge_method']==['S256']
    assert 'code_verifier' not in data['url'] and params['response_type']==['code']
    return data['state']


def finish(client,state,json=True):
    params={'state':state,'code':'synthetic-google-code'}
    if json:params['format']='json'
    return client.get('/api/v1/auth/oauth/google/callback',params=params,follow_redirects=False)


def test_google_binding_preserves_both_accounts_and_bound_login_ignores_email(client,google):
    a,b=google['ids']
    with client.app.state.session_factory() as db:
        before={row.id:row.password_hash for row in db.scalars(select(User))}
        refreshes=db.scalar(select(func.count()).select_from(RefreshToken))
    response=finish(client,start(client,google));assert response.status_code==200
    assert response.json()['data']['provider']=='google' and 'access_token' not in response.text
    assert 'yanshi_refresh' not in response.headers.get('set-cookie','')
    with client.app.state.session_factory() as db:
        assert {row.id:row.password_hash for row in db.scalars(select(User))}==before
        link=db.scalar(select(UserAuth).where(UserAuth.provider=='google'))
        assert link.user_id==a and link.provider_uid==google_oidc.identity_key('opaque-google-user')
        assert db.get(LearningRecord,(a,'google-a-private')) and db.get(LearningRecord,(b,'google-b-private'))
        assert db.scalar(select(func.count()).select_from(RefreshToken))==refreshes
        event=db.scalar(select(Audit).where(Audit.action=='auth.oauth_bind'))
        assert 'opaque-google-user' not in event.detail and 'never-persist' not in event.detail
    google['changes']['email']='a-new-contact@example.invalid'
    result=finish(client,start(client,google,False));assert result.status_code==200
    assert result.json()['data']['user']['id']==a
    assert google['id_token'] not in result.text and 'never-persist-upstream-access' not in result.text


def test_unknown_google_identity_never_merges_by_email_or_creates_fake_credentials(client,google):
    result=finish(client,start(client,google,False));assert result.status_code==409
    with client.app.state.session_factory() as db:
        assert db.scalar(select(func.count()).select_from(User))==3
        assert db.scalar(select(func.count()).select_from(UserAuth))==0
    result=finish(client,start(client,google,False),False)
    assert result.status_code==303 and result.headers['location'].endswith('/login?oauth_error=google_bind_required')
    assert 'yanshi_refresh' not in result.headers.get('set-cookie','')


@pytest.mark.parametrize('case',['issuer','audience','expired','future_iat','nonce','missing_nonce','missing_exp','subject_type','subject_length','authorized_party','multiple_audiences','bool_exp','unknown_kid','hmac','unsigned','signature','jku'])
def test_google_rejects_invalid_proofs_before_binding(client,google,case):
    state=start(client,google)
    changes={'issuer':{'iss':'https://untrusted.example.invalid'},'audience':{'aud':'another-app'},'expired':{'exp':int(time.time())-1},
             'future_iat':{'iat':int(time.time())+120},'nonce':{'nonce':'wrong-nonce'},'subject_type':{'sub':123},'subject_length':{'sub':'x'*256},
             'authorized_party':{'azp':'another-app'},'multiple_audiences':{'aud':['synthetic-google-client','another-app']},'bool_exp':{'exp':True}}
    google['changes'].update(changes.get(case,{}))
    if case.startswith('missing_'):google['omit']=[case.removeprefix('missing_')]
    if case=='unknown_kid':google['kid']='unrecognized'
    if case=='hmac':google['algorithm']='HS256'
    if case=='unsigned':google['algorithm']='none'
    if case=='signature':google['sign_key']=1
    if case=='jku':google['headers']={'jku':'https://untrusted.example.invalid/jwks'}
    result=finish(client,state);assert result.status_code==502,result.text
    assert 'synthetic-google-secret' not in result.text and 'never-persist' not in result.text and google['id_token'] not in result.text
    assert finish(client,state).status_code==400
    with client.app.state.session_factory() as db:assert db.scalar(select(func.count()).select_from(UserAuth))==0


def test_google_caches_public_keys_and_refreshes_unknown_rotation_kid(client,google):
    assert finish(client,start(client,google)).status_code==200
    assert google['requests'].count(google_oidc.JWKS_URL)==1
    assert finish(client,start(client,google,False)).status_code==200
    assert google['requests'].count(google_oidc.JWKS_URL)==1
    google.update(kid='synthetic-b',sign_key=1,published=1)
    assert finish(client,start(client,google,False)).status_code==200
    assert google['requests'].count(google_oidc.JWKS_URL)==2


def test_google_issuer_alias_has_same_subject_identity(client,google):
    assert finish(client,start(client,google)).status_code==200
    google['changes']['iss']='accounts.google.com'
    result=finish(client,start(client,google,False));assert result.status_code==200
    assert result.json()['data']['user']['id']==google['ids'][0]


def test_google_binding_rechecks_credentials_after_network_and_cannot_move_identity(client,google):
    a,b=google['ids'];state=start(client,google)
    def revoked():
        with client.app.state.session_factory() as db:db.get(User,a).token_version+=1;db.commit()
    google['on_token']=revoked
    assert finish(client,state).status_code==401
    with client.app.state.session_factory() as db:assert db.scalar(select(func.count()).select_from(UserAuth))==0


def test_google_identity_owned_by_other_account_cannot_move(client,google):
    _,b=google['ids']
    with client.app.state.session_factory() as db:
        db.add(UserAuth(user_id=b,provider='google',provider_uid=google_oidc.identity_key('opaque-google-user')));db.commit()
    result=finish(client,start(client,google));assert result.status_code==409
    with client.app.state.session_factory() as db:assert db.scalar(select(UserAuth).where(UserAuth.provider=='google')).user_id==b


def test_google_unlink_revokes_sessions_and_keeps_original_data(client,google):
    response=finish(client,start(client,google));id=response.json()['data']['binding_id']
    client.app.state.settings.auth_channels='email'
    response=client.post(f'/api/v1/auth/bindings/{id}/revoke',headers=h(google['auth']),json={'password':'Google2028'})
    assert response.status_code==200 and response.json()['data']['reauthenticate']
    assert client.get('/api/v1/auth/me',headers=h(google['auth'])).status_code==401
    restored=login(client,'google-a@test.com','Google2028');assert restored['user']['id']==google['ids'][0]
    with client.app.state.session_factory() as db:assert db.get(LearningRecord,(google['ids'][0],'google-a-private'))


def test_google_credential_and_password_only_gates(client):
    settings=client.app.state.settings;settings.auth_channels='email,google'
    assert 'google' not in settings.enabled_auth_channels
    settings.google_client_id='id';assert 'google' not in settings.enabled_auth_channels
    settings.google_client_secret='secret';assert 'google' in settings.enabled_auth_channels
    settings.auth_password_only=True;assert settings.enabled_auth_channels==['email']
    assert client.get('/api/v1/auth/oauth/google/authorize').status_code==403


def test_google_does_not_extend_legacy_admin_identity(client,google):
    owner=login(client,'admin@test.com','Admin2028')
    assert client.post('/api/v1/auth/bindings/google/authorize',headers=h(owner),json={'password':'Admin2028'}).status_code==403
    with client.app.state.session_factory() as db:
        db.add(UserAuth(user_id=owner['user']['id'],provider='google',provider_uid=google_oidc.identity_key('opaque-google-user')));db.commit()
    result=finish(client,start(client,google,False));assert result.status_code==403


def test_google_state_provider_and_client_configuration_are_bound(client,google):
    state=start(client,google)
    assert client.get('/api/v1/auth/oauth/github/callback',params={'state':state,'code':'code','format':'json'}).status_code==400
    assert google['requests']==[]
    state=start(client,google)
    client.app.state.settings.google_client_id='different-app'
    assert finish(client,state).status_code==400
    assert google['requests']==[]


def test_google_cancellation_returns_to_account_or_login_without_network(client,google):
    state=start(client,google)
    response=client.get('/api/v1/auth/oauth/google/callback',params={'state':state,'error':'access_denied'},follow_redirects=False)
    assert response.status_code==303 and response.headers['location'].endswith('/me/account?binding_error=cancelled')
    state=start(client,google,False)
    response=client.get('/api/v1/auth/oauth/google/callback',params={'state':state,'error':'access_denied'},follow_redirects=False)
    assert response.status_code==303 and response.headers['location'].endswith('/login?oauth_error=google_unavailable')
    assert google['requests']==[]


def test_google_login_completion_is_http_only_once_and_survives_same_session_refresh(client,google):
    from app.routers.oauth import COMPLETION_COOKIE,COMPLETION_PATH
    assert finish(client,start(client,google)).status_code==200
    response=finish(client,start(client,google,False),False)
    assert response.status_code==307 and response.headers['location'].endswith('/login?oauth_complete=1')
    assert 'oauth_ticket=' not in response.headers['location'] and 'access_token' not in response.headers['location']
    assert response.headers['referrer-policy']=='no-referrer'
    cookie=next(c for c in response.headers.get_list('set-cookie') if c.startswith(COMPLETION_COOKIE+'='))
    assert 'HttpOnly' in cookie and 'SameSite=lax' in cookie and 'Max-Age=120' in cookie and 'Path='+COMPLETION_PATH in cookie
    assert client.post('/api/v1/auth/refresh',json={}).status_code==200
    result=client.post(COMPLETION_PATH,json={});assert result.status_code==200
    assert result.json()['data']['user']['id']==google['ids'][0]
    assert client.cookies.get(COMPLETION_COOKIE) is None
    assert client.post(COMPLETION_PATH,json={}).status_code==400


def test_google_completion_rejects_switched_account_without_clearing_its_cookie(client,google):
    from app.routers.oauth import COMPLETION_PATH
    from app.services.security import REFRESH_COOKIE
    assert finish(client,start(client,google)).status_code==200
    assert finish(client,start(client,google,False),False).status_code==307
    b=login(client,'google-b@test.com','Google2028');cookie=client.cookies.get(REFRESH_COOKIE)
    assert client.post(COMPLETION_PATH,json={}).status_code==401
    assert client.cookies.get(REFRESH_COOKIE)==cookie
    assert client.get('/api/v1/auth/me',headers=h(b)).status_code==200
    assert client.post(COMPLETION_PATH,json={}).status_code==400


def test_cookie_completion_flag_alone_does_not_authenticate(client,google):
    from app.routers.oauth import COMPLETION_PATH
    assert client.post(COMPLETION_PATH,json={}).status_code==400
    client.app.state.settings.auth_password_only=True
    assert client.post(COMPLETION_PATH,json={}).status_code==403


def test_legacy_ticket_exchange_requires_same_current_session(client,google):
    from app.services.transient import digest
    store=client.app.state.transient
    store.set('oauth-ticket:'+digest('legacy-compatible-ticket'),json.dumps(google['auth']),120)
    result=client.post('/api/v1/auth/oauth/exchange',json={'ticket':'legacy-compatible-ticket'})
    assert result.status_code==200 and result.json()['data']['user']['id']==google['ids'][0]
    store.set('oauth-ticket:'+digest('legacy-switched-ticket'),json.dumps(google['auth']),120)
    login(client,'google-b@test.com','Google2028')
    assert client.post('/api/v1/auth/oauth/exchange',json={'ticket':'legacy-switched-ticket'}).status_code==401


def test_existing_github_browser_login_uses_cookie_completion_too(client,google,monkeypatch):
    from app.routers import oauth
    from app.routers.oauth import COMPLETION_PATH
    settings=client.app.state.settings
    settings.auth_channels='email,github,google';settings.github_client_id='synthetic-github';settings.github_client_secret='synthetic-secret'
    with client.app.state.session_factory() as db:
        db.add(UserAuth(user_id=google['ids'][0],provider='github',provider_uid='github-existing'));db.commit()
    async def existing(*_):return 'github-existing','合成旧渠道','','google-a@test.com'
    monkeypatch.setattr(oauth,'_github_profile',existing)
    state=client.get('/api/v1/auth/oauth/github/authorize').json()['data']['state']
    response=client.get('/api/v1/auth/oauth/github/callback',params={'state':state,'code':'synthetic-code'},follow_redirects=False)
    assert response.status_code==307 and response.headers['location'].endswith('/login?oauth_complete=1')
    assert 'oauth_ticket=' not in response.headers['location']
    assert client.post(COMPLETION_PATH,json={}).json()['data']['user']['id']==google['ids'][0]
