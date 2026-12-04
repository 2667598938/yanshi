import json
import pytest
from sqlalchemy import select, func, update

from app.models import User, UserAuth, LearningRecord, RefreshToken, Audit
from app.routers import oauth
from app.services.security import hash_password, REFRESH_COOKIE
from app.tests.conftest import login
from app.time import utcnow


@pytest.fixture
def binding_accounts(client, monkeypatch):
    settings = client.app.state.settings
    settings.auth_channels = 'email,github'
    settings.github_client_id = 'binding-test-client'
    settings.github_client_secret = 'binding-test-secret'
    with client.app.state.session_factory() as db:
        users = []
        for name in ['binding-a', 'binding-b']:
            user = User(email=name+'@test.com', nickname=name, role='member', password_hash=hash_password('Binding2028'))
            db.add(user); db.flush(); users.append(user.id)
            db.add(LearningRecord(user_id=user.id, id=name+'-private', body=json.dumps({'id':name+'-private','type':'task','title':name})))
        db.commit()
    async def profile(*_):
        return '501', '合成 GitHub 身份', '', 'binding-b@test.com'
    monkeypatch.setattr(oauth, '_github_profile', profile)
    auth = login(client, 'binding-a@test.com', 'Binding2028')
    return users, auth


def headers(auth):
    return {'Authorization':'Bearer '+auth['access_token']}


def start(client, auth, password='Binding2028'):
    return client.post('/api/v1/auth/bindings/github/authorize', headers=headers(auth), json={'password':password})


def finish(client, state):
    return client.get('/api/v1/auth/oauth/github/callback', params={'state':state,'code':'synthetic-binding-code','format':'json'})


def test_binding_requires_current_password_and_never_echoes_it(client, binding_accounts):
    _, auth = binding_accounts
    response = start(client, auth, 'Incorrect2028')
    assert response.status_code == 400
    assert 'Incorrect2028' not in response.text
    assert client.cookies.get('yanshi_oauth_state') is None
    with client.app.state.session_factory() as db:
        assert db.scalar(select(func.count()).select_from(UserAuth)) == 0


def test_explicit_binding_preserves_both_accounts_and_does_not_issue_session(client, binding_accounts):
    (a, b), auth = binding_accounts
    with client.app.state.session_factory() as db:
        original = {row.id:row.password_hash for row in db.scalars(select(User))}
        refresh_count = db.scalar(select(func.count()).select_from(RefreshToken))
    response = start(client, auth); assert response.status_code == 200
    state = response.json()['data']['state']
    assert 'code_challenge_method=S256' in response.json()['data']['url']
    result = finish(client, state); assert result.status_code == 200
    assert result.json()['data']['bound'] is True
    assert 'access_token' not in result.text and 'yanshi_refresh' not in result.headers.get('set-cookie','')
    assert finish(client, state).status_code == 400
    with client.app.state.session_factory() as db:
        assert {row.id:row.password_hash for row in db.scalars(select(User))} == original
        row = db.scalar(select(UserAuth).where(UserAuth.provider_uid == '501'))
        assert row.user_id == a
        assert db.get(LearningRecord,(a,'binding-a-private')) is not None
        assert db.get(LearningRecord,(b,'binding-b-private')) is not None
        assert db.scalar(select(func.count()).select_from(RefreshToken)) == refresh_count
        event = db.scalar(select(Audit).where(Audit.action == 'auth.oauth_bind'))
        assert event.actor_id == a and event.user_id == a
        assert 'Binding2028' not in event.detail and '501' not in event.detail
    # The provider's email belongs to B; the explicitly bound subject must still log into A.
    data = client.get('/api/v1/auth/oauth/github/authorize').json()['data']
    signed_in = finish(client, data['state'])
    assert signed_in.status_code == 200 and signed_in.json()['data']['user']['id'] == a


def test_binding_cannot_move_an_identity_owned_by_another_user(client, binding_accounts):
    (a, b), auth = binding_accounts
    with client.app.state.session_factory() as db:
        db.add(UserAuth(user_id=b,provider='github',provider_uid='501'));db.commit()
    state = start(client,auth).json()['data']['state']
    response = finish(client,state);assert response.status_code == 409
    with client.app.state.session_factory() as db:
        assert db.scalar(select(UserAuth).where(UserAuth.provider_uid=='501')).user_id == b
        assert db.scalar(select(func.count()).select_from(UserAuth).where(UserAuth.user_id==a)) == 0


def test_binding_rejects_changed_browser_account_and_consumes_state(client,binding_accounts):
    _,auth=binding_accounts
    state=start(client,auth).json()['data']['state']
    old_cookie=client.cookies.get(REFRESH_COOKIE)
    login(client,'binding-b@test.com','Binding2028')
    assert finish(client,state).status_code == 401
    client.cookies.set(REFRESH_COOKIE,old_cookie,path='/api/v1/auth')
    assert finish(client,state).status_code == 400
    with client.app.state.session_factory() as db:assert db.scalar(select(func.count()).select_from(UserAuth)) == 0


@pytest.mark.parametrize('change',['password','session','status'])
def test_binding_rechecks_authority_after_provider_request(client,monkeypatch,binding_accounts,change):
    (a,_),auth=binding_accounts
    state=start(client,auth).json()['data']['state']
    async def changed_profile(*_):
        with client.app.state.session_factory() as db:
            user=db.get(User,a)
            if change=='password':user.token_version+=1
            elif change=='status':user.status='banned'
            else:db.execute(update(RefreshToken).where(RefreshToken.user_id==a).values(revoked_at=utcnow()))
            db.commit()
        return '501','合成身份','','binding-b@test.com'
    monkeypatch.setattr(oauth,'_github_profile',changed_profile)
    assert finish(client,state).status_code == 401
    with client.app.state.session_factory() as db:assert db.scalar(select(func.count()).select_from(UserAuth)) == 0


def test_binding_survives_refresh_rotation_with_same_login_session(client,binding_accounts):
    _,auth=binding_accounts
    state=start(client,auth).json()['data']['state']
    assert client.post('/api/v1/auth/refresh',json={}).status_code == 200
    assert finish(client,state).status_code == 200


def test_unbind_verifies_retained_password_and_revokes_old_sessions(client,binding_accounts):
    (a,_),auth=binding_accounts
    state=start(client,auth).json()['data']['state'];result=finish(client,state)
    assert result.status_code==200;binding_id=result.json()['data']['binding_id']
    url=f'/api/v1/auth/bindings/{binding_id}/revoke'
    assert client.post(url,headers=headers(auth),json={'password':'Incorrect2028'}).status_code == 400
    response=client.post(url,headers=headers(auth),json={'password':'Binding2028'})
    assert response.status_code==200 and response.json()['data']['reauthenticate'] is True
    assert 'access_token' not in response.text
    assert client.get('/api/v1/auth/me',headers=headers(auth)).status_code==401
    assert client.post('/api/v1/auth/refresh',json={}).status_code==401
    again=login(client,'binding-a@test.com','Binding2028');assert again['user']['id']==a
    with client.app.state.session_factory() as db:
        assert db.get(UserAuth,binding_id) is None
        assert db.get(LearningRecord,(a,'binding-a-private')) is not None


def test_no_cookie_or_disabled_retained_method_prevents_binding_or_unlink(client,binding_accounts):
    (_,b),auth=binding_accounts
    current=client.cookies.get(REFRESH_COOKIE);client.cookies.clear()
    assert start(client,auth).status_code==401
    client.cookies.set(REFRESH_COOKIE,current,path='/api/v1/auth')
    state=start(client,auth).json()['data']['state'];result=finish(client,state);assert result.status_code==200
    binding_id=result.json()['data']['binding_id'];client.app.state.settings.auth_channels='github'
    assert client.post(f'/api/v1/auth/bindings/{binding_id}/revoke',headers=headers(auth),json={'password':'Binding2028'}).status_code==409
    with client.app.state.session_factory() as db:assert db.get(UserAuth,binding_id) is not None


def test_binding_list_is_private_and_unavailable_channels_keep_links(client, binding_accounts):
    (a,b),auth = binding_accounts
    with client.app.state.session_factory() as db:
        db.add_all([UserAuth(user_id=a,provider='github',provider_uid='501',nickname='my identity'),
                    UserAuth(user_id=b,provider='github',provider_uid='secret-foreign-subject',nickname='foreign')])
        db.commit()
    client.app.state.settings.auth_channels = 'email'
    response = client.get('/api/v1/auth/bindings',headers=headers(auth))
    assert response.status_code == 200
    data = response.json()['data']
    assert len(data['items']) == 1 and data['items'][0]['nickname'] == 'my identity'
    assert not data['items'][0]['available'] and not data['can_bind_github']
    assert 'provider_uid' not in response.text and 'secret-foreign-subject' not in response.text
    assert 'foreign' not in response.text
    # Closing new authorizations must not trap existing users in an unwanted binding.
    result = client.post(f"/api/v1/auth/bindings/{data['items'][0]['id']}/revoke", headers=headers(auth),json={'password':'Binding2028'})
    assert result.status_code == 200


def test_binding_is_idempotent_for_same_owner(client,binding_accounts):
    (a,_),auth = binding_accounts
    with client.app.state.session_factory() as db:
        row = UserAuth(user_id=a,provider='github',provider_uid='501');db.add(row);db.commit();original=row.id
    state = start(client,auth).json()['data']['state']
    result = finish(client,state)
    assert result.status_code == 200
    assert result.json()['data'] == {'bound':True,'provider':'github','binding_id':original,'already_bound':True}
    with client.app.state.session_factory() as db:
        assert db.scalar(select(func.count()).select_from(UserAuth)) == 1


@pytest.mark.parametrize('setting,value',[('github_client_id','another-app'),('public_origin','https://different.example.invalid')])
def test_binding_rejects_changed_provider_configuration(client,binding_accounts,setting,value):
    _,auth = binding_accounts
    state = start(client,auth).json()['data']['state']
    setattr(client.app.state.settings,setting,value)
    assert finish(client,state).status_code == 400
    with client.app.state.session_factory() as db:
        assert db.scalar(select(func.count()).select_from(UserAuth)) == 0


def test_foreign_binding_cannot_be_removed(client,binding_accounts):
    (_,b),auth = binding_accounts
    with client.app.state.session_factory() as db:
        row = UserAuth(user_id=b,provider='github',provider_uid='501');db.add(row);db.commit();foreign=row.id
    result = client.post(f'/api/v1/auth/bindings/{foreign}/revoke',headers=headers(auth),json={'password':'Binding2028'})
    assert result.status_code == 404
    with client.app.state.session_factory() as db:
        assert db.get(UserAuth,foreign).user_id == b


def test_legacy_admin_cannot_add_credentials_through_member_binding(client,binding_accounts):
    admin = login(client,'admin@test.com','Admin2028')
    assert not client.get('/api/v1/auth/bindings',headers=headers(admin)).json()['data']['can_bind_github']
    assert start(client,admin,'Admin2028').status_code == 403
    with client.app.state.session_factory() as db:
        assert db.scalar(select(func.count()).select_from(UserAuth)) == 0


def test_two_accounts_cannot_claim_the_same_provider_identity(client,binding_accounts,monkeypatch):
    from concurrent.futures import ThreadPoolExecutor
    import asyncio
    import threading
    from fastapi.testclient import TestClient
    (a,b),auth = binding_accounts
    barrier = threading.Barrier(2)
    async def simultaneous_profile(*_):
        await asyncio.to_thread(barrier.wait, timeout=10)
        return '501', '合成 GitHub 身份', '', 'binding-b@test.com'
    monkeypatch.setattr(oauth, '_github_profile', simultaneous_profile)
    state_a = start(client,auth).json()['data']['state']
    with TestClient(client.app) as other:
        auth_b = login(other,'binding-b@test.com','Binding2028')
        state_b = start(other,auth_b).json()['data']['state']
        with ThreadPoolExecutor(max_workers=2) as pool:
            first = pool.submit(finish,client,state_a)
            second = pool.submit(finish,other,state_b)
            responses = [first.result(),second.result()]
        assert sorted(r.status_code for r in responses) == [200,409]
        winner = a if responses[0].status_code == 200 else b
    with client.app.state.session_factory() as db:
        rows = db.scalars(select(UserAuth)).all()
        assert len(rows) == 1 and rows[0].user_id == winner
        assert db.get(LearningRecord,(a,'binding-a-private')) is not None
        assert db.get(LearningRecord,(b,'binding-b-private')) is not None


@pytest.mark.parametrize('password',['', '敏'*73, {'password':'DoNotEcho2028'}])
def test_binding_validation_never_returns_password_inputs(client,binding_accounts,password):
    _,auth = binding_accounts
    response = start(client,auth,password)
    assert response.status_code == 400
    assert 'DoNotEcho2028' not in response.text and '敏' not in response.text


@pytest.mark.parametrize('failure,reason',[('cancelled','cancelled'),('provider','unavailable'),('conflict','conflict'),('session','session_changed'),('disabled','unavailable')])
def test_browser_binding_failures_return_to_fixed_account_page(client,binding_accounts,monkeypatch,failure,reason):
    from app.errors import ApiError
    (a,b),auth = binding_accounts
    state = start(client,auth).json()['data']['state']
    cookie = client.cookies.get(REFRESH_COOKIE)
    if failure == 'conflict':
        with client.app.state.session_factory() as db:
            db.add(UserAuth(user_id=b,provider='github',provider_uid='501'));db.commit()
    elif failure == 'session':
        login(client,'binding-b@test.com','Binding2028')
        cookie = client.cookies.get(REFRESH_COOKIE)
    elif failure == 'disabled':
        client.app.state.settings.auth_channels = 'email'
    async def broken_profile(*_):
        raise ApiError(502,50201,'private-provider-message','secret-provider-detail')
    if failure == 'provider': monkeypatch.setattr(oauth,'_github_profile',broken_profile)
    params = {'state':state,'code':'synthetic-binding-code','return_to':'https://untrusted.example.invalid'}
    if failure == 'cancelled':
        params.pop('code');params['error']='access_denied'
    response = client.get('/api/v1/auth/oauth/github/callback',params=params,follow_redirects=False)
    assert response.status_code == 303
    assert response.headers['location'] == client.app.state.settings.public_origin.rstrip('/')+'/me/account?binding_error='+reason
    assert 'secret' not in response.text and 'private-provider' not in response.headers['location']
    assert client.cookies.get(REFRESH_COOKIE) == cookie
    assert client.cookies.get('yanshi_oauth_state') is None
    assert 'yanshi_refresh' not in response.headers.get('set-cookie','')
    with client.app.state.session_factory() as db:
        assert db.scalar(select(func.count()).select_from(UserAuth).where(UserAuth.user_id==a)) == 0
        assert db.get(LearningRecord,(a,'binding-a-private')) is not None
        assert db.get(LearningRecord,(b,'binding-b-private')) is not None
    assert finish(client,state).status_code in (400,403)


def test_json_binding_provider_failure_preserves_error_status(client,binding_accounts,monkeypatch):
    from app.errors import ApiError
    _,auth = binding_accounts
    state = start(client,auth).json()['data']['state']
    async def broken(*_): raise ApiError(502,50201,'GitHub 暂时不可用')
    monkeypatch.setattr(oauth,'_github_profile',broken)
    response = finish(client,state)
    assert response.status_code == 502
    assert 'location' not in response.headers
