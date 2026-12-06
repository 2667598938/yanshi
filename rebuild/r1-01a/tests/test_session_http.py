from fastapi.testclient import TestClient
from backend.api import create_app
from test_challenges import service
from test_registration import confirmation_fixture


def test_t31_t36_t37_t46_same_origin_cookie_session(service):
    registration,intent,data,kdf = confirmation_fixture(service)
    registration.confirm(intent['intent_id'],data,'confirm',kdf)
    origin = 'https://yanshi.invalid'
    client = TestClient(create_app(service[0],registration,origin), base_url=origin)
    headers = {'Origin':origin}
    logged = client.post('/api/v1/auth/login', headers=headers,
        json={'identifier':'Student@example.invalid','password':data['new_password']})
    assert logged.status_code == 200
    body = logged.json()
    assert set(body) == {'access_token','expires_at','session_id'}
    refresh = '__Host-yanshi-refresh'
    csrf = '__Host-yanshi-csrf'
    cookie_lines = logged.headers.get_list('set-cookie')
    assert all('Secure' in line and 'Path=/' in line and 'SameSite=strict' in line and 'Domain=' not in line for line in cookie_lines)
    assert any(line.startswith(refresh+'=') and 'HttpOnly' in line for line in cookie_lines)
    assert any(line.startswith(csrf+'=') and 'HttpOnly' not in line for line in cookie_lines)
    old_cookie = client.cookies.get(refresh)
    old_csrf = client.cookies.get(csrf)
    for values in [headers, {'Origin':'https://foreign.invalid','X-CSRF-Token':old_csrf}]:
        assert client.post('/api/v1/auth/refresh', json={},headers=values).status_code == 401
    rotated = client.post('/api/v1/auth/refresh',json={},headers={**headers, 'X-CSRF-Token':old_csrf})
    assert rotated.status_code == 200 and rotated.json()['session_id'] == body['session_id']
    assert old_cookie != client.cookies.get(refresh) and old_csrf != client.cookies.get(csrf)
    access = {'Authorization':'Bearer '+rotated.json()['access_token']}
    listing = client.get('/api/v1/me/sessions',headers=access).json()['items']
    assert len(listing) == 1 and listing[0]['id'] == body['session_id']
    path = '/api/v1/me/sessions/'+body['session_id']+'/revoke'
    logout = client.post(path,headers={**headers,**access,'Idempotency-Key':'logout'},json={'expected_revision':listing[0]['revision']})
    assert logout.status_code == 200 and logout.json()['data']['revoked'] is True
    assert client.cookies.get(refresh) is None and client.cookies.get(csrf) is None
    assert client.get('/api/v1/me/sessions',headers=access).status_code == 401
    assert client.post(path,headers={**headers,**access,'Idempotency-Key':'logout'},json={'expected_revision':'0'}).status_code == 401



def test_logout_in_old_tab_preserves_new_session_cookie(service):
    registration, intent, data, kdf = confirmation_fixture(service)
    registration.confirm(intent['intent_id'], data, 'confirm', kdf)
    origin = 'https://yanshi.invalid'
    client = TestClient(create_app(service[0], registration, origin), base_url=origin)
    headers = {'Origin': origin}
    credentials = {'identifier': 'Student@example.invalid', 'password': data['new_password']}

    old = client.post('/api/v1/auth/login', headers=headers, json=credentials).json()
    new = client.post('/api/v1/auth/login', headers=headers, json=credentials).json()
    assert new['session_id'] != old['session_id']
    refresh_cookie = '__Host-yanshi-refresh'
    csrf_cookie = '__Host-yanshi-csrf'
    refresh = client.cookies.get(refresh_cookie)
    csrf = client.cookies.get(csrf_cookie)
    assert refresh and csrf

    old_access = {'Authorization': 'Bearer ' + old['access_token']}
    sessions = client.get('/api/v1/me/sessions', headers=old_access).json()['items']
    old_session = next(item for item in sessions if item['id'] == old['session_id'])
    revoke = client.post(
        '/api/v1/me/sessions/' + old['session_id'] + '/revoke',
        headers={**headers, **old_access, 'Idempotency-Key': 'logout-old-tab'},
        json={'expected_revision': old_session['revision']},
    )
    assert revoke.status_code == 200
    assert not revoke.headers.get_list('set-cookie')
    assert client.cookies.get(refresh_cookie) == refresh
    assert client.cookies.get(csrf_cookie) == csrf
    assert client.get('/api/v1/me/sessions', headers=old_access).status_code == 401

    rotated = client.post('/api/v1/auth/refresh', json={}, headers={**headers, 'X-CSRF-Token': csrf})
    assert rotated.status_code == 200
    assert rotated.json()['session_id'] == new['session_id']
