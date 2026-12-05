import asyncio
import httpx
import pytest
from app.tests.test_ai import friend
from app.services.ai import fetch_models, failed_catalog

@pytest.mark.parametrize('status,code',[(401,'AI_KEY_INVALID'),(402,'AI_NO_QUOTA'),(404,'AI_NO_MODELS_API'),(429,'AI_RATE_LIMITED'),(500,'AI_UPSTREAM_ERROR')])
def test_model_catalog_classifies_without_exposing_provider_secrets(monkeypatch,status,code):
 transport=httpx.MockTransport(
  lambda request:httpx.Response(status,json={'error':'secret-provider-key'},headers={'Retry-After':'99'})
 )
 real_client=httpx.AsyncClient
 monkeypatch.setattr(httpx,'AsyncClient',lambda **kwargs:real_client(**dict(kwargs, transport=transport)))
 result=asyncio.run(fetch_models('https://api.deepseek.com/v1','private-key'))
 assert not result and result.error['code']==code
 assert 'secret-provider-key' not in str(result.error) and 'private-key' not in str(result.error)
 if status==429:assert result.error['retry_after']==99


def _mock_catalog_response(monkeypatch, payload):
    transport = httpx.MockTransport(lambda request: httpx.Response(200, json=payload))
    real_client = httpx.AsyncClient
    monkeypatch.setattr(
        httpx, 'AsyncClient', lambda **kwargs: real_client(**dict(kwargs, transport=transport))
    )


def test_fetch_models_returns_all_models_past_old_200_cap(monkeypatch):
    rows = [{'id': f'vendor/model-{i}'} for i in range(350)]
    _mock_catalog_response(monkeypatch, {'data': rows})
    result = asyncio.run(fetch_models('https://www.678api.com/v1', 'mock-key'))
    assert len(result) == 350
    assert result[0] == 'vendor/model-0' and result[-1] == 'vendor/model-349'
    assert len(result.details) == 350


def test_fetch_models_accepts_models_key_and_deduplicates(monkeypatch):
    _mock_catalog_response(
        monkeypatch,
        {'models': [{'id': 'a'}, {'id': 'b'}, {'id': 'a'}, {'id': ''}, {'nope': 'c'}]},
    )
    result = asyncio.run(fetch_models('https://www.678api.com/v1', 'mock-key'))
    assert result == ['a', 'b']

@pytest.mark.parametrize("code", ["AI_KEY_INVALID", "AI_PERMISSION_DENIED"])
def test_force_refresh_permission_errors_evict_cached_catalog(client,friend,monkeypatch,code):
 calls=[]
 async def models(*args):
  calls.append(1)
  return ['real-model'] if len(calls)==1 else failed_catalog(code)
 monkeypatch.setattr('app.services.ai.fetch_models',models)
 body={'provider':'deepseek','api_key':'secret-test'}
 assert client.post('/api/v1/ai/models',headers=friend,json=body).json()['data']['models']==['real-model']
 assert client.post('/api/v1/ai/models',headers=friend,json=body).json()['data']['cached']
 failed=client.post('/api/v1/ai/models',headers=friend,json={**body,'force_refresh':True}).json()['data']
 assert len(calls)==2 and failed['models']==[] and failed['error']['code']==code
 retried=client.post('/api/v1/ai/models',headers=friend,json=body).json()['data']
 assert len(calls)==3 and retried['models']==[] and retried['error']['code']==code


def test_concurrent_catalog_requests_share_one_provider_call(client,friend,monkeypatch):
 from concurrent.futures import ThreadPoolExecutor
 from threading import Barrier
 gate=Barrier(2);calls=[]
 async def models(*args):
  calls.append(1);await asyncio.sleep(0.15);return ['one-real-model']
 monkeypatch.setattr('app.services.ai.fetch_models',models)
 def request(_):
  gate.wait(timeout=5)
  response=client.post('/api/v1/ai/models',headers=friend,json={'provider':'deepseek','api_key':'concurrent-key','force_refresh':True})
  assert response.status_code==200,response.text
  return response.json()['data']
 with ThreadPoolExecutor(max_workers=2) as pool:results=list(pool.map(request,range(2)))
 assert len(calls)==1
 assert all(r['models']==['one-real-model'] for r in results)
