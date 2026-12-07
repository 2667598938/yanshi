from datetime import timedelta
from fastapi.testclient import TestClient
from test_challenges import service
from backend.api import create_app
from backend.database import transaction
from backend.registration import Registration


def test_t08_shared_network_budget_and_recovery(service):
    challenges, clock, inbox = service
    challenges.network_sends_per_minute = 2
    origin = 'https://yanshi.invalid'
    api = create_app(challenges, Registration(challenges), origin)
    campus = TestClient(api, client=('192.0.2.8', 4010))
    elsewhere = TestClient(api, client=('192.0.2.9', 4010))

    def request(client, name, forwarded='192.0.2.99'):
        return client.post('/api/v1/auth/challenges', headers={
            'Origin': origin, 'Idempotency-Key': 'issue-' + name, 'X-Forwarded-For': forwarded,
        }, json={'channel': 'email', 'purpose': 'registration', 'target': name + '@example.invalid'})

    first = request(campus, 'reader')
    second = request(campus, 'writer')
    assert first.status_code == second.status_code == 200
    assert first.json()['challenge_id'] != second.json()['challenge_id']
    assert request(campus, 'reader').json() == first.json()
    refused = request(campus, 'third', forwarded='192.0.2.10')
    assert refused.status_code == 429 and refused.headers['retry-after'] == '60'
    assert refused.json()['code'] == 'RATE_LIMITED' and len(inbox) == 2
    assert request(elsewhere, 'third').status_code == 200
    clock[0] += timedelta(seconds=60)
    assert request(campus, 'fourth').status_code == 200
    with transaction() as conn:
        groups = conn.execute("SELECT count(*) AS n FROM auth_rate_attempts WHERE kind='network_issue' GROUP BY target_digest ORDER BY n").fetchall()
        assert [r['n'] for r in groups] == [1, 3]
        assert conn.execute('SELECT count(*) AS n FROM accounts').fetchone()['n'] == 0
