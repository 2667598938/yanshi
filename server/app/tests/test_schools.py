from concurrent.futures import ThreadPoolExecutor
from threading import Barrier

from app.tests.test_attachment import register_friend, upload
from app.tests.test_group_v1 import headers


def test_album_appends_are_atomic_and_retries_do_not_duplicate(client):
    owner = headers(client)
    path = '/api/v1/schools/album-test'
    images = [upload(client, '/api/v1/attachments/image', owner, 'school').json()['data']['key']
              for _ in range(3)]
    created = client.post('/api/v1/schools', headers=owner, json={
        'key': 'album-test', 'name': '相册学校', 'album_keys': images[:1], 'info': {'city': '上海'},
    })
    assert created.status_code == 200, created.text
    barrier = Barrier(2, timeout=10)

    def append(image):
        barrier.wait()
        return client.post(f'{path}/album', headers=owner, json={'album_keys': [image]})

    with ThreadPoolExecutor(max_workers=2) as executor:
        for response in executor.map(append, images[1:]):
            assert response.status_code == 200, response.text

    saved = client.get(path, headers=owner).json()['data']
    assert len(saved['album_keys']) == 3
    assert saved['album_keys'][0] == images[0]
    assert set(saved['album_keys']) == set(images)
    assert saved['info'] == {'city': '上海'}

    retried = client.post(f'{path}/album', headers=owner, json={'album_keys': [images[1], images[1]]})
    assert retried.status_code == 200, retried.text
    assert retried.json()['data'] == saved

    stale = client.put(path, headers=owner, json={
        'album_keys': images[:1], 'expected_updated_at': created.json()['data']['updated_at'],
    })
    assert stale.status_code == 409
    assert client.get(path, headers=owner).json()['data'] == saved

    edited = client.put(path, headers=owner, json={
        'album_keys': images[1:], 'expected_updated_at': saved['updated_at'],
    })
    assert edited.status_code == 200, edited.text
    assert edited.json()['data']['album_keys'] == images[1:]


def test_album_append_only_accepts_accessible_school_attachments(client):
    owner = headers(client)
    peer = register_friend(client, owner, 'album-peer@test.com', '相册同学')
    school = client.post('/api/v1/schools', headers=owner, json={'key': 'album-test', 'name': '本人院校'})
    assert school.status_code == 200, school.text
    path = '/api/v1/schools/album-test/album'
    peer_image = upload(client, '/api/v1/attachments/image', peer, 'school').json()['data']['key']
    wrong_type = upload(client, '/api/v1/attachments/image', owner, 'mistake').json()['data']['key']

    assert client.post(path, headers=peer, json={'album_keys': [peer_image]}).status_code == 404
    assert client.post(path, headers=owner, json={'album_keys': [peer_image]}).status_code == 400
    assert client.post(path, headers=owner, json={'album_keys': [wrong_type]}).status_code == 400
    assert client.get('/api/v1/schools/album-test', headers=owner).json()['data']['album_keys'] == []
