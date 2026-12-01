import json
from concurrent.futures import ThreadPoolExecutor
import threading
import time
import pytest
from app.tests.test_ai import friend
from app.tests.test_attachment import upload
from app.tests.conftest import login
from app.tests.test_community import ADMIN, h
from app.tests.test_sync import send, session


def save_key(client, headers, images=False, tools=False):
    result = client.put('/api/v1/ai/key', headers=headers, json={'provider': 'deepseek',
        'model': 'test-model', 'api_key': 'secret-test-key-12345',
        'supports_images': images, 'supports_tools': tools})
    assert result.status_code == 200, result.text


def test_mistake_capture_uses_only_the_owned_screenshot(client, friend, monkeypatch):
    save_key(client, friend, images=True)
    key = upload(client, '/api/v1/attachments/image', friend, 'ai').json()['data']['key']
    async def call(base, key, model, messages, max_tokens):
        assert [m['role'] for m in messages] == ['system', 'user']
        assert messages[1]['content'][1]['image_url']['url'].startswith('data:image/jpeg;base64,')
        return {'content': '```json\n{"content":"求不定积分","reason":"method"}\n```'}
    monkeypatch.setattr('app.services.ai.call_openai', call)
    result = client.post('/api/v1/ai/mistake-extract', headers=friend, json={'image_key': key})
    assert result.status_code == 200, result.text
    assert result.json()['data'] == {'content': '求不定积分', 'reason': 'method'}
    assert not client.get('/api/v1/ai/conversations', headers=friend).json()['data']
    assert client.get('/api/v1/ai/usage', headers=friend).json()['data']['requests'] == 1


def test_image_payload_history_and_cross_account_denied(client, friend, monkeypatch):
    save_key(client, friend, images=True)
    key = upload(client, '/api/v1/attachments/image', friend, 'ai').json()['data']['key']
    captured = []
    async def call(base, key, model, messages, max_tokens):
        captured.append(messages)
        return {'content': 'image answer', 'prompt_tokens': 3, 'completion_tokens': 4, 'latency_ms': 5}
    monkeypatch.setattr('app.services.ai.call_openai', call)
    cid = client.post('/api/v1/ai/conversations', headers=friend, json={}).json()['data']['id']
    result = client.post('/api/v1/ai/chat', headers=friend,
        json={'content': 'explain image', 'image_keys': [key], 'conversation_id': cid})
    assert result.status_code == 200, result.text
    assert captured[0][-1]['content'][1]['image_url']['url'].startswith('data:image/jpeg;base64,')
    assert client.post('/api/v1/ai/chat', headers=friend,
        json={'content': 'follow up', 'conversation_id': cid}).status_code == 200
    assert isinstance(captured[1][2]['content'], list)
    messages = client.get(f'/api/v1/ai/conversations/{cid}', headers=friend).json()['data']['messages']
    assert messages[0]['image_keys'] == [key]
    ah = h(login(client, **ADMIN)['access_token'])
    client.put('/api/v1/admin/members/1', headers=ah, json={'vip_action': 'grant', 'vip_days': 30, 'note': 'test images entitlement'})
    save_key(client, ah, images=True)
    wrong = client.post('/api/v1/ai/chat', headers=ah, json={'content': 'steal image', 'image_keys': [key]})
    assert wrong.status_code == 400
    assert client.get('/api/v1/ai/usage', headers=ah).json()['data']['requests'] == 0
    save_key(client, friend, images=False)
    assert client.post('/api/v1/ai/chat', headers=friend,
        json={'content': 'image', 'image_keys': [key]}).status_code == 400


def test_same_conversation_busy_lease_and_failure_release(client, friend, monkeypatch):
    save_key(client, friend)
    cid = client.post('/api/v1/ai/conversations', headers=friend, json={}).json()['data']['id']
    entered, release = threading.Event(), threading.Event()
    async def slow(*args):
        import asyncio
        entered.set()
        await asyncio.to_thread(release.wait, 10)
        return {'content': 'done'}
    monkeypatch.setattr('app.services.ai.call_openai', slow)
    with ThreadPoolExecutor(2) as pool:
        running = pool.submit(client.post, '/api/v1/ai/chat', headers=friend,
            json={'content': 'first', 'conversation_id': cid})
        assert entered.wait(5)
        try:
            assert client.post('/api/v1/ai/chat', headers=friend,
                json={'content': 'overlap', 'conversation_id': cid}).status_code == 409
            assert client.delete(f'/api/v1/ai/conversations/{cid}', headers=friend).status_code == 409
        finally: release.set()
        assert running.result().status_code == 200
    assert client.post('/api/v1/ai/chat', headers=friend,
        json={'content': 'after completion', 'conversation_id': cid}).status_code == 200


@pytest.mark.parametrize('flag', ['use_tools', 'use_search'])
def test_p3a_tools_no_longer_rejected_when_configured(client, friend, flag, monkeypatch):
    # P3-a：V1 的 403 门已拆除；配好工具模型 + Brave Key 后工具请求应正常走 agent。
    save_key(client, friend, tools=True)
    client.app.state.settings.ai_tools_enabled = True
    client.app.state.settings.brave_search_api_key = 'legacy-config'

    async def fake_model_step(base, key, payload):
        assert any(m.get('role') == 'user' and '允许只读工具' in str(m.get('content'))
                   for m in payload['messages'])
        return ({'content': 'agent answer', 'tool_calls': []},
                {'prompt_tokens': 1, 'completion_tokens': 1})

    monkeypatch.setattr('app.services.ai_agent.model_step', fake_model_step)
    result = client.post('/api/v1/ai/chat', headers=friend,
                         json={'content': '允许只读工具', flag: True})
    assert result.status_code == 200, result.text
    assert result.json()['data']['reply'] == 'agent answer'
    assert client.get('/api/v1/ai/usage', headers=friend).json()['data']['requests'] == 1


def test_personal_school_images_stay_private_and_reject_wrong_biz(client, friend):
    ah = h(login(client, **ADMIN)['access_token'])
    key = upload(client, '/api/v1/attachments/image', ah, 'school').json()['data']['key']
    private = upload(client, '/api/v1/attachments/image', ah, 'mistake').json()['data']['key']
    assert client.get('/api/v1/attachments/view', headers=friend, params={'key': key}).status_code == 404
    assert client.put('/api/v1/admin/schools/pku', headers=ah,
        json={'logo_key': key, 'album_keys': [key]}).status_code == 200
    assert client.get('/api/v1/attachments/view', headers=friend, params={'key': key}).status_code == 404
    assert client.put('/api/v1/admin/schools/pku', headers=ah, json={'album_keys': [private]}).status_code == 400
    assert client.put('/api/v1/admin/schools/pku', headers=ah, json={'logo_key': '', 'album_keys': []}).status_code == 200
    assert client.get('/api/v1/attachments/view', headers=friend, params={'key': key}).status_code == 404
