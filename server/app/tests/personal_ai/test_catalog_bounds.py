"""Bound a pathological provider in the test double itself; never hang a runner or call upstream."""
import asyncio
import httpx
from app.services import ai


def test_CAT_S01_alternating_cursor_cycle_is_refused_within_first_cycle(monkeypatch):
    seen = []
    class FakeClient:
        def __init__(self, **kwargs):
            pass
        async def __aenter__(self):
            return self
        async def __aexit__(self, *args):
            pass
        async def get(self, url, headers=None, params=None):
            cursor=(params or {}).get("after_id")
            seen.append(cursor)
            if len(seen)>6:
                raise httpx.TimeoutException("synthetic upstream stop protects the audit runner")
            return httpx.Response(200,json={
                "data":[{"id":"synthetic-duplicate"}],"has_more":True,
                "last_id":"a" if cursor!="a" else "b"})
    monkeypatch.setattr(ai.httpx,"AsyncClient",FakeClient)
    catalog=asyncio.run(ai.fetch_models("https://provider.invalid","synthetic-key","claude"))
    assert len(seen)<=3, "repeated non-adjacent cursor was not detected: "+str(seen)
    assert not catalog and getattr(catalog,"error",None), "incomplete catalog cannot masquerade as complete"
