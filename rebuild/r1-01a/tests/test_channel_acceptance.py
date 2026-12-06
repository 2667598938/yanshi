from datetime import timedelta
from uuid import UUID

import pytest
from fastapi.testclient import TestClient
from backend.api import create_app
from backend.database import transaction
from backend.registration import Registration
from backend.security import NORMALIZATION_VERSION
from test_challenges import service, issue


def test_t01_t02_health_and_environment(service):
    challenges, _, inbox = service
    registration = Registration(challenges)
    origin = 'https://yanshi.invalid'
    with pytest.raises(RuntimeError):
        create_app(challenges, registration, origin, environment='production')
    client = TestClient(create_app(challenges, registration, origin))
    providers = '/api/v1/auth/providers'
    rows = client.get(providers).json()['items']
    assert len(rows) == 13 and all(set(row) == {'provider_key', 'readiness'} for row in rows)
    assert {r['provider_key'] for r in rows if r['readiness'] == 'test_ready'} == {'email_password','email_otp'}
    challenges.adapter.healthy = None
    rows = client.get(providers).json()['items']
    assert next(r['readiness'] for r in rows if r['provider_key'] == 'email_otp') == 'disabled'
    rejected = client.post('/api/v1/auth/challenges', headers={'Origin': origin,'Idempotency-Key':'unhealthy'},
        json={'target':'learner@example.invalid','channel':'email','purpose':'registration'})
    assert rejected.status_code == 503 and inbox == {}


def test_t06_budget_applies_across_purposes(service):
    app, clock, inbox = service
    digest = app.secrets.digest('target', [NORMALIZATION_VERSION, 'Student@example.invalid'])
    # A synthetic historical event from another purpose consumes the same budget.
    # This fixture does not activate any other verification channel.
    with transaction() as conn:
        for i in range(5):
            conn.execute("INSERT INTO auth_rate_attempts(target_digest,purpose,kind,occurred_at) VALUES (%s,'other-purpose','issue',%s)",
                         (digest, clock[0] - timedelta(seconds=3599-i)))
    from backend.challenges import Rejected
    with pytest.raises(Rejected) as denied:
        issue(app)
    assert denied.value.status == 429 and not inbox
    clock[0] += timedelta(seconds=1)
    assert issue(app)['state'] == 'delivered' and len(inbox) == 1


def test_t09_same_preverification_response_for_known_and_new_emails(service):
    challenges, clock, _ = service
    origin = 'https://yanshi.invalid'
    client = TestClient(create_app(challenges, Registration(challenges), origin))
    known = 'known@example.invalid'
    with transaction() as conn:
        pid = conn.execute("INSERT INTO principals(kind,status,auth_epoch,permission_epoch) VALUES ('user','active',0,0) RETURNING id").fetchone()['id']
        conn.execute("INSERT INTO accounts(principal_id,public_handle,status,registered_at,deletion_state) VALUES (%s,'known-test','active',%s,'none')", (pid,clock[0]))
        conn.execute("INSERT INTO auth_identities(principal_id,provider_key,issuer,app_namespace,subject_digest,status,verified_at,normalization_version) VALUES (%s,'email_password','email','synthetic',%s,'active',%s,%s)",
                     (pid, challenges.secrets.digest('target',[NORMALIZATION_VERSION,known]),clock[0],NORMALIZATION_VERSION))
    def request(target, key):
        return client.post('/api/v1/auth/challenges',headers={'Origin':origin,'Idempotency-Key':key},
                           json={'channel':'email','purpose':'registration','target':target})
    a, b = request(known,'known'), request('new@example.invalid','new')
    assert a.status_code == b.status_code == 200
    first, second = a.json(), b.json()
    assert UUID(first.pop('challenge_id')) != UUID(second.pop('challenge_id'))
    assert first == second
    assert request('invalid','invalid').status_code == 422
