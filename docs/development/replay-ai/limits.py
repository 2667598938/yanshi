"""Copy into a disposable server/app/tests checkout. See README.md for pinned inputs."""

import os
from uuid import uuid4

import pytest
from test_ai_isolated_wallet import (
    AI,
    balance,
    data,
    events,
    grant,
    upstream,  # noqa: F401
    wallet,  # noqa: F401
    wallet_database,  # noqa: F401
)


@pytest.mark.parametrize("char", ["研", "𠀀"], ids=["bmp", "supplementary"])
def test_message_limits(wallet, upstream, char):
    limit = int(os.environ["EXPECTED_LIMIT"])
    advertised = os.environ["EXPECTED_CATALOG"]
    client, _, member, _, _, model_id, _ = wallet
    calls = upstream[0]
    catalog = data(client.get(AI + "/catalog", headers=member))
    if advertised == "absent":
        assert "max_message_chars" not in catalog
    else:
        assert catalog["max_message_chars"] == int(advertised) == limit

    grant(wallet, 500_000)
    for size in sorted({4000, 4001, 8192, 8193, 32000, 32001, limit, limit + 1}):
        body = {"model_id": model_id, "content": char * size}
        before = balance(wallet)["available"]
        count = len(calls)
        quote = client.post(AI + "/quotes", headers=member, json=body)
        assert len(calls) == count and balance(wallet)["reserved"] == 0
        if size <= limit:
            body["quote_id"] = data(quote)["quote_id"]
        body["request_id"] = str(uuid4())
        run = client.post(AI + "/runs", headers=member, json=body)
        if size > limit:
            for response in (quote, run):
                assert (response.status_code, response.json()["code"]) == (400, 40001)
            assert len(calls) == count
            assert balance(wallet)["available"] == before
        else:
            last = events(run)[-1]
            assert last["type"] == "done"
            receipt = last["receipt"]
            assert receipt["quote_id"] == body["quote_id"]
            assert calls[-1][2]["messages"][-1] == {"role": "user", "content": body["content"]}
            replay = client.post(AI + "/runs", headers=member, json=body)
            assert events(replay)[-1]["receipt"] == receipt
            assert len(calls) == count + 1
            assert before - balance(wallet)["available"] == receipt["debited_units"] > 0
        assert balance(wallet)["reserved"] == 0
