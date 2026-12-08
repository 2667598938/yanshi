from threading import Barrier
from concurrent.futures import ThreadPoolExecutor
import pytest

from backend.challenges import Rejected
from backend.database import transaction
from backend.sessions import Sessions
from test_challenges import service
from test_registration import confirmation_fixture


def test_t37_t38_t39_refresh_generation_and_replay(service):
    registration, intent, payload, kdf = confirmation_fixture(service)
    registration.confirm(intent['intent_id'], payload, 'register', kdf)
    challenges, clock, _ = service
    sessions = Sessions(challenges.secrets, kdf, challenges.clock)
    first, old_refresh, old_csrf = sessions.login('Student@example.invalid', payload['new_password'])
    other, _, _ = sessions.login('Student@example.invalid', payload['new_password'])
    for header, cookie in [(None, None), ('incorrect', old_csrf), ('incorrect', 'incorrect')]:
        with pytest.raises(Rejected):
            sessions.refresh(old_refresh, header, cookie)
    with transaction() as conn:
        assert conn.execute('SELECT count(*) AS n FROM refresh_credentials WHERE consumed_at IS NOT NULL').fetchone()['n'] == 0
    current, _, current_csrf = sessions.refresh(old_refresh, old_csrf, old_csrf)
    with pytest.raises(Rejected):
        sessions.refresh(old_refresh, current_csrf, current_csrf)
    assert sessions.list(current['access_token'])['items']
    with pytest.raises(Rejected):
        sessions.refresh(old_refresh, old_csrf, old_csrf)
    with pytest.raises(Rejected):
        sessions.list(current['access_token'])
    assert sessions.list(other['access_token'])['items']
    with transaction() as conn:
        events = conn.execute("SELECT payload FROM domain_outbox WHERE event_type='SessionRevoked'").fetchall()
        assert events == [{'payload': {'session_id': first['session_id'], 'auth_epoch': '0'}}]

    # Two simultaneous legitimate submissions of the same generation.
    fresh, token, csrf = sessions.login('Student@example.invalid', payload['new_password'])
    barrier = Barrier(2)
    def rotate():
        barrier.wait(timeout=5)
        try:
            return sessions.refresh(token, csrf, csrf)[0]
        except Rejected as denial:
            assert denial.status == 401
            return None
    with ThreadPoolExecutor(max_workers=2) as pool:
        futures = [pool.submit(rotate) for _ in range(2)]
        winners = [value for future in futures if (value := future.result(timeout=10))]
    assert len(winners) == 1
    with pytest.raises(Rejected):
        sessions.list(winners[0]['access_token'])
    with transaction() as conn:
        assert conn.execute("SELECT count(*) AS n FROM refresh_credentials WHERE session_id=%s", (fresh['session_id'],)).fetchone()['n'] == 2
        assert conn.execute("SELECT count(*) AS n FROM refresh_credentials WHERE session_id=%s AND revoked_at IS NULL", (fresh['session_id'],)).fetchone()['n'] == 0
