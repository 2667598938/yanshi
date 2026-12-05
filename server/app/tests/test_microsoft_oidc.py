import json
import time
from urllib.parse import parse_qs
import httpx
import jwt
import pytest
from sqlalchemy import select,func
from app.config import Settings
from app.models import User,UserAuth,LearningRecord
from app.services import microsoft_oidc as ms
from app.services.security import hash_password
from app.tests.conftest import login
from app.tests.test_google_oidc import signing_keys,public_key

CLIENT='11111111-2222-3333-4444-555555555555'
TENANT='aaaaaaaa-bbbb-cccc-dddd-eeeeeeeeeeee'
OTHER='bbbbbbbb-cccc-dddd-eeee-ffffffffffff'


@pytest.fixture
def microsoft(client,monkeypatch,signing_keys):
    settings=client.app.state.settings
    settings.auth_channels='email,microsoft';settings.microsoft_client_id=CLIENT;settings.microsoft_client_secret='synthetic-microsoft-secret'
    with client.app.state.session_factory() as db:
        ids=[]
        for name in ['microsoft-a','microsoft-b']:
            user=User(email=name+'@test.com',nickname=name,role='member',password_hash=hash_password('Microsoft2028'))
            db.add(user);db.flush();ids.append(user.id)
            db.add(LearningRecord(user_id=user.id,id=name+'-private',body=json.dumps({'id':name+'-private','type':'session','actualSec':300})))
        db.commit()
    auth=login(client,'microsoft-a@test.com','Microsoft2028')
    fixture={'ids':ids,'auth':auth,'nonce':'','changes':{},'omit':[],'client_id':CLIENT,'authority':'common',
             'key_issuer':ms.HOST+'/{tenantid}/v2.0','requests':[],'on_token':None}
    real=httpx.AsyncClient
    def handler(request):
        fixture['requests'].append(str(request.url))
        if str(request.url)==ms.HOST+'/'+fixture['authority']+'/oauth2/v2.0/token':
            data=parse_qs(request.content.decode())
            assert data['client_id']==[fixture['client_id']] and data['client_secret']==['synthetic-microsoft-secret']
            assert data['grant_type']==['authorization_code'] and len(data['code_verifier'][0])>=43
            assert data['redirect_uri']==[settings.public_origin.rstrip('/')+'/api/v1/auth/oauth/microsoft/callback']
            if fixture['on_token']:fixture['on_token']()
            changes=fixture['changes'];tenant=changes.get('tid',TENANT)
            claims={'iss':ms.HOST+'/'+str(tenant)+'/v2.0','tid':tenant,'ver':'2.0','sub':'same-subject',
                    'aud':fixture['client_id'],'iat':int(time.time())-1,'exp':int(time.time())+300,
                    'nonce':fixture['nonce'],'name':'合成 Microsoft 身份','email':'microsoft-b@test.com',**changes}
            for name in fixture['omit']:claims.pop(name,None)
            token=jwt.encode(claims,signing_keys[0],algorithm='RS256',headers={'kid':'synthetic-ms'})
            fixture['token']=token
            return httpx.Response(200,json={'id_token':token,'access_token':'never-store-microsoft-access'})
        if str(request.url)==ms.HOST+'/'+fixture['authority']+'/discovery/v2.0/keys':
            key={**public_key(signing_keys[0],'synthetic-ms')}
            if fixture['key_issuer'] is not None:key['issuer']=fixture['key_issuer']
            return httpx.Response(200,json={'keys':[key]},headers={'cache-control':'public, max-age=300'})
        raise AssertionError('Unexpected endpoint: '+str(request.url))
    monkeypatch.setattr(ms.httpx,'AsyncClient',lambda **kwargs:real(transport=httpx.MockTransport(handler),**kwargs))
    return fixture


def h(auth):return {'Authorization':'Bearer '+auth['access_token']}

def start(client,fixture,binding=True):
    fixture['authority']=client.app.state.settings.microsoft_tenant
    response=client.post('/api/v1/auth/bindings/microsoft/authorize',headers=h(fixture['auth']),json={'password':'Microsoft2028'}) if binding else client.get('/api/v1/auth/oauth/microsoft/authorize')
    assert response.status_code==200,response.text
    data=response.json()['data'];params=parse_qs(data['url'].split('?',1)[1])
    fixture['nonce']=params['nonce'][0]
    assert data['url'].startswith(ms.authorization_url(fixture['authority']))
    assert params['code_challenge_method']==['S256'] and params['scope']==['openid email profile']
    assert 'code_verifier' not in data['url']
    return data['state']

def finish(client,state,json=True):
    params={'state':state,'code':'synthetic-ms-code'}
    if json:params['format']='json'
    return client.get('/api/v1/auth/oauth/microsoft/callback',params=params,follow_redirects=False)


@pytest.mark.parametrize('tenant',[TENANT,ms.PERSONAL_TENANT])
def test_personal_and_organization_accounts_bind_and_log_into_original_user(client,microsoft,tenant):
    a,b=microsoft['ids'];microsoft['changes']['tid']=tenant
    with client.app.state.session_factory() as db:before={u.id:u.password_hash for u in db.scalars(select(User))}
    result=finish(client,start(client,microsoft));assert result.status_code==200,result.text
    with client.app.state.session_factory() as db:
        row=db.scalar(select(UserAuth).where(UserAuth.provider=='microsoft'))
        assert row.user_id==a and row.provider_uid==ms.identity_key(tenant,CLIENT,'same-subject')
        assert {u.id:u.password_hash for u in db.scalars(select(User))}==before
        assert db.get(LearningRecord,(a,'microsoft-a-private')) and db.get(LearningRecord,(b,'microsoft-b-private'))
    result=finish(client,start(client,microsoft,False),False)
    assert result.status_code==307 and result.headers['location'].endswith('/login?oauth_complete=1')
    assert client.post('/api/v1/auth/oauth/complete',json={}).json()['data']['user']['id']==a


def test_same_subject_is_separate_across_tenants_and_apps(client,microsoft):
    assert finish(client,start(client,microsoft)).status_code==200
    microsoft['changes']['tid']=OTHER
    assert finish(client,start(client,microsoft,False)).status_code==409
    microsoft['changes']['tid']=TENANT
    microsoft['client_id']='22222222-3333-4444-5555-666666666666'
    client.app.state.settings.microsoft_client_id=microsoft['client_id']
    assert finish(client,start(client,microsoft,False)).status_code==409
    with client.app.state.session_factory() as db:
        assert db.scalar(select(func.count()).select_from(User))==3
        assert db.scalar(select(func.count()).select_from(UserAuth))==1


@pytest.mark.parametrize('case',['issuer','tenant','version','nonce','audience','key_issuer','missing_key_issuer','missing_tid'])
def test_rejects_invalid_tenant_and_key_scope_or_identity_proof(client,microsoft,case):
    changes={'issuer':{'iss':ms.HOST+'/'+OTHER+'/v2.0'},'tenant':{'tid':'../untrusted'},'version':{'ver':'1.0'},'nonce':{'nonce':'wrong'},'audience':{'aud':'00000003-0000-0000-c000-000000000000'}}
    microsoft['changes'].update(changes.get(case,{}))
    if case=='key_issuer':microsoft['key_issuer']=ms.HOST+'/'+OTHER+'/v2.0'
    if case=='missing_key_issuer':microsoft['key_issuer']=None
    if case=='missing_tid':microsoft['omit']=['tid']
    state=start(client,microsoft)
    result=finish(client,state);assert result.status_code==502,result.text
    assert microsoft['token'] not in result.text and 'synthetic-microsoft-secret' not in result.text
    assert all(url.startswith(ms.HOST+'/') for url in microsoft['requests'])
    assert finish(client,state).status_code==400
    with client.app.state.session_factory() as db:assert db.scalar(select(func.count()).select_from(UserAuth))==0


@pytest.mark.parametrize('authority,tenant,accepted',[('organizations',TENANT,True),('organizations',ms.PERSONAL_TENANT,False),('consumers',ms.PERSONAL_TENANT,True),('consumers',TENANT,False),(TENANT,TENANT,True),(TENANT,OTHER,False)])
def test_configured_authority_boundary(client,microsoft,authority,tenant,accepted):
    client.app.state.settings.microsoft_tenant=authority;microsoft['changes']['tid']=tenant
    result=finish(client,start(client,microsoft));assert result.status_code==(200 if accepted else 502),result.text


def test_exact_consumer_key_issuer_cannot_sign_another_tenant(client,microsoft):
    microsoft['key_issuer']=ms.HOST+'/'+ms.PERSONAL_TENANT+'/v2.0'
    result=finish(client,start(client,microsoft));assert result.status_code==502


def test_inflight_authority_or_credentials_change_rejects_result(client,microsoft):
    state=start(client,microsoft)
    microsoft['on_token']=lambda:setattr(client.app.state.settings,'microsoft_tenant',TENANT)
    assert finish(client,state).status_code==400
    with client.app.state.session_factory() as db:assert db.scalar(select(func.count()).select_from(UserAuth))==0


def test_unknown_identity_and_conflicting_owner_never_merge_by_email(client,microsoft):
    assert finish(client,start(client,microsoft,False)).status_code==409
    with client.app.state.session_factory() as db:
        db.add(UserAuth(user_id=microsoft['ids'][1],provider='microsoft',provider_uid=ms.identity_key(TENANT,CLIENT,'same-subject')));db.commit()
    assert finish(client,start(client,microsoft)).status_code==409
    with client.app.state.session_factory() as db:assert db.scalar(select(UserAuth).where(UserAuth.provider=='microsoft')).user_id==microsoft['ids'][1]


def test_microsoft_unlink_revokes_old_grants_and_retains_email_identity(client,microsoft):
    result=finish(client,start(client,microsoft));binding=result.json()['data']['binding_id']
    response=client.post(f'/api/v1/auth/bindings/{binding}/revoke',headers=h(microsoft['auth']),json={'password':'Microsoft2028'})
    assert response.status_code==200
    assert client.get('/api/v1/auth/me',headers=h(microsoft['auth'])).status_code==401
    assert login(client,'microsoft-a@test.com','Microsoft2028')['user']['id']==microsoft['ids'][0]


def test_microsoft_configuration_is_closed_without_credentials_and_rejects_untrusted_authority():
    settings=Settings(_env_file=None,auth_password_only=False,auth_channels='email,microsoft')
    assert 'microsoft' not in settings.enabled_auth_channels
    settings.microsoft_client_id=CLIENT;assert 'microsoft' not in settings.enabled_auth_channels
    settings.microsoft_client_secret='synthetic';assert 'microsoft' in settings.enabled_auth_channels
    settings.auth_password_only=True;assert settings.enabled_auth_channels==['email']
    with pytest.raises(ValueError):Settings(_env_file=None,microsoft_tenant='https://untrusted.invalid')
    assert Settings(_env_file=None,microsoft_tenant='ORGANIZATIONS',microsoft_client_id=CLIENT.upper()).microsoft_tenant=='organizations'
