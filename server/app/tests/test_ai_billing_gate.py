from datetime import timedelta

from test_ai_isolated_wallet import balance, send, wallet, wallet_database
from test_ai_platform_gateway import AI, data, upstream
from test_ai_supplier_budget import budgets, save
from test_purchased_credits import BASE, PACK, create_pack, order_pack

from app.models.ai import AIPlatformModel
from app.time import utcnow


def test_paid_gate_rechecks_price_and_budget_before_sale_and_run(wallet, upstream):
    client, _, member, _, _, mid, sessions = wallet
    create_pack(wallet, mode="manual")
    budgets(wallet)
    before = balance(wallet)
    settings = client.app.state.settings
    settings.environment = "development"

    def status():
        return data(client.get(AI + "/credit-availability", headers=member))

    assert client.get(AI + "/credit-availability").status_code == 401
    assert status()["reason"] == "pricing_invalid"

    def purchase():
        return client.post(BASE + "quotes", headers=member, json={"sku": PACK["sku"]})

    def quote():
        return client.post(AI + "/quotes", headers=member, json={"model_id": mid, "content": "ok"})

    assert purchase().status_code == 409
    assert quote().status_code == 409
    assert send(wallet, "missing-price").status_code == 409
    price = dict(
        version="fixture-1",
        input_units_per_million=1000,
        output_units_per_million=2000,
        max_output=64,
    )

    def publish(delta):
        with sessions.begin() as db:
            model = db.get(AIPlatformModel, mid)
            model.user_credit_pricing = {
                "published": dict(price, effective_at=(utcnow() + delta).isoformat() + "Z")
            }
            model.supplier_rates = dict(
                currency="USD", input_minor_per_million=10, output_minor_per_million=10
            )

    publish(timedelta(days=1))
    assert quote().status_code == 409
    publish(timedelta(days=-1))
    assert purchase().status_code == 200
    original = data(quote())
    assert status()["can_buy_credits"] and status()["can_spend"]
    price["version"] = "fixture-2"
    publish(timedelta(days=-1))
    assert send(wallet, "expired-price", quote_id=original["quote_id"]).json()["code"] == 40923
    settings.ai_isolated_free_enabled = True
    assert status()["reason"] == "free_mode"
    assert purchase().status_code == 409
    settings.ai_isolated_free_enabled = False
    settings.ai_isolated_wallet_enabled = False
    assert status()["reason"] == "wallet_disabled" and status()["balance"] == before
    assert purchase().status_code == 409
    settings.ai_isolated_wallet_enabled = True
    data(save(wallet, "models", mid, paused=True))
    assert quote().status_code == 409
    assert status()["models"][0]["reason"] == "budget_paused"
    assert send(wallet, "paused-model").status_code == 409
    assert purchase().status_code == 409
    data(save(wallet, "models", mid, daily=0))
    assert status()["reason"] == "budget_exhausted"
    assert balance(wallet) == before and not upstream[0]


def test_purchase_requires_budget_for_shortest_quotable_message(wallet, upstream):
    client, _, member, _, _, mid, sessions = wallet
    create_pack(wallet, mode="manual")
    # One minor unit per input byte and output token: 128 overhead + 1 byte + 64 output.
    budgets(wallet, daily=500, ceiling=193)
    before = balance(wallet)
    with sessions.begin() as db:
        model = db.get(AIPlatformModel, mid)
        model.user_credit_pricing = {
            "published": dict(
                version="minimum",
                effective_at=utcnow().isoformat() + "Z",
                input_units_per_million=1000,
                output_units_per_million=2000,
                max_output=64,
            )
        }
        model.supplier_rates = dict(
            currency="USD", input_minor_per_million=1_000_000, output_minor_per_million=1_000_000
        )
    client.app.state.settings.environment = "development"

    def quote(content):
        return client.post(
            AI + "/quotes", headers=member, json={"model_id": mid, "content": content}
        )

    def purchase():
        return client.post(BASE + "quotes", headers=member, json={"sku": PACK["sku"]})

    def check_availability(expected):
        status = data(client.get(AI + "/credit-availability", headers=member))
        assert status["can_buy_credits"] is expected
        assert status["can_spend"] is expected
        assert status["models"][0]["credit_quotable"] is expected
        catalog = data(client.get(AI + "/catalog", headers=member))
        assert [m["id"] for m in catalog["models"]] == ([mid] if expected else [])

    check_availability(True)
    confirmation = data(purchase())["confirmation"]
    assert quote("x").status_code == 200
    assert quote("字").json()["code"] == 40928

    data(save(wallet, "models", mid, daily=500, ceiling=192))
    assert quote("x").json()["code"] == 40928
    check_availability(False)
    assert purchase().json()["code"] == 40928
    payload = dict(sku=PACK["sku"], idempotency_key="minimum-450", confirmation=confirmation)
    order = client.post(BASE + "manual-orders", headers=member, json=payload)
    assert order.json()["code"] == 40928
    assert send(wallet, "minimum-450", content="x").json()["code"] == 40928
    assert balance(wallet) == before and not upstream[0]


def test_queued_sandbox_checkout_rechecks_credit_gate(wallet, upstream):
    client, _, member, _, _, mid, sessions = wallet
    create_pack(wallet)
    budgets(wallet)
    order = order_pack(wallet)
    path = BASE + "orders/" + order["order_no"]
    data(client.post(path + "/pay", headers=member, json={"provider": "sandbox"}))
    before = balance(wallet)
    settings = client.app.state.settings
    settings.environment = "development"
    settings.ai_isolated_free_enabled = True
    assert client.post(path + "/sandbox-pay", headers=member).status_code == 409
    assert balance(wallet) == before and not upstream[0]
    settings.ai_isolated_free_enabled = False
    with sessions.begin() as db:
        model = db.get(AIPlatformModel, mid)
        model.user_credit_pricing = {
            "published": dict(
                version="synthetic",
                effective_at=utcnow().isoformat() + "Z",
                input_units_per_million=1000,
                output_units_per_million=2000,
                max_output=64,
            )
        }
        model.supplier_rates = dict(
            currency="USD", input_minor_per_million=1, output_minor_per_million=1
        )
    paid = data(client.post(path + "/sandbox-pay", headers=member))
    assert paid["payment_status"] == "paid"
    after = balance(wallet)
    assert after["available"] == before["available"] + PACK["token_units"]
    settings.ai_isolated_free_enabled = True
    assert data(client.post(path + "/sandbox-pay", headers=member))["payment_status"] == "paid"
    assert balance(wallet) == after and not upstream[0]
