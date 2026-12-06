from test_challenges import service
from test_registration import policy
from backend.api import create_app
from backend.registration import Registration
from fastapi.testclient import TestClient

def test_http_origin_schema_and_no_store(service):
    app,now,inbox=service;policy();client=TestClient(create_app(app,Registration(app),'https://yanshi.invalid'))
    payload={'purpose':'registration','channel':'email','target':'Student@example.invalid'}
    assert client.post('/api/v1/auth/challenges',json=payload).status_code==401
    headers={'Origin':'https://yanshi.invalid','Idempotency-Key':'http-one'}
    r=client.post('/api/v1/auth/challenges',json=payload,headers=headers)
    assert r.status_code==200 and r.headers['cache-control']=='no-store'
    assert r.headers['referrer-policy']=='no-referrer'
    cid=r.json()['challenge_id']
    v=client.post(f'/api/v1/auth/challenges/{cid}/verify',json={'proof':inbox[cid]},headers=headers);assert v.status_code==200
    intent=client.post('/api/v1/auth/registration-intents',json={'verification_ticket':v.json()['verification_ticket']},headers=headers);assert intent.status_code==200
    assert client.get('/api/v1/auth/legal-documents').status_code==200
    assert client.post('/api/v1/auth/challenges',json={**payload,'extra':'forbidden'},headers=headers).status_code==422

def test_provider_planning_and_disabled_gate(service):
    from backend.database import transaction
    app,now,inbox=service;client=TestClient(create_app(app,Registration(app),'https://yanshi.invalid'))
    listing=client.get('/api/v1/auth/providers').json()['items'];assert len(listing)==13
    assert sum(x['readiness']=='test_ready' for x in listing)==1
    with transaction() as c:c.execute("UPDATE auth_providers SET status='disabled' WHERE provider_key='email_otp'")
    assert all(x['readiness']=='disabled' for x in client.get('/api/v1/auth/providers').json()['items'])
    r=client.post('/api/v1/auth/challenges',json={'purpose':'registration','channel':'email','target':'student@example.invalid'},headers={'Origin':'https://yanshi.invalid','Idempotency-Key':'disabled'})
    assert r.status_code==503
    assert inbox=={}
