from fastapi.testclient import TestClient
from psycopg.types.json import Jsonb

from test_challenges import service
from test_registration import policy
from backend.api import create_app
from backend.database import transaction
from backend.registration import Registration


def test_t21_legal_pages(service):
    challenges, _, _ = service
    terms = policy()
    with transaction() as conn:
        def add(key, status):
            return conn.execute(
                "INSERT INTO legal_documents(document_key,version,content_ref,content_hash,published_at,status) "
                "VALUES (%s,2,%s,decode('07','hex'),now(),%s) RETURNING id",
                (key, '/legal/' + key, status)
            ).fetchone()['id']
        policy_id = add('privacy', 'published')
        draft = add('draft', 'draft')
        add('unlisted', 'published')
        conn.execute('UPDATE auth_registration_policy_guard SET active_legal_ids=%s',
                     (Jsonb([str(terms), str(policy_id), str(draft)]),))
    client = TestClient(create_app(challenges, Registration(challenges), 'https://yanshi.invalid'))
    url = '/api/v1/auth/legal-documents'
    first = client.get(url, params={'limit': 1})
    assert first.status_code == 200
    page = first.json()
    assert [doc['id'] for doc in page['items']] == [str(policy_id)]
    cursor = page['next_cursor']
    second = client.get(url, params={'limit': 1, 'cursor': cursor}).json()
    assert [doc['id'] for doc in second['items']] == [str(terms)]
    assert second['items'][0]['version'] == '1' and second['next_cursor'] is None
    assert second['items'][0]['content_ref'] == '/legal/synthetic-terms-v1'
    for query in ('limit=0', 'limit=101', 'limit=1&limit=2', 'bad=query', 'cursor=', 'cursor=invalid'):
        assert client.get(url + '?' + query).status_code == 422
    with transaction() as conn:
        conn.execute('UPDATE auth_registration_policy_guard SET active_legal_set_version=active_legal_set_version+1')
    assert client.get(url, params={'cursor': cursor}).status_code == 422
    with transaction() as conn:
        conn.execute("UPDATE legal_documents SET content_ref='storage/private.pdf' WHERE id=%s", (terms,))
    response = client.get(url)
    assert response.status_code == 503 and 'storage/private.pdf' not in response.text
