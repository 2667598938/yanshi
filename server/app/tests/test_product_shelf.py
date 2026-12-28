"""商品草稿、可见范围、并发编辑与订单快照。"""

from concurrent.futures import ThreadPoolExecutor
from threading import Barrier

from app.tests.test_checkout import ADMIN, BASE, SKU, accounts


def test_product_lifecycle_preserves_existing_terms(client):
    admin, user = accounts(client, "manual")
    product = dict(
        sku="pack-study",
        kind="token",
        title="加油包",
        price_cents=1000,
        token_units=300,
        active=False,
    )
    products = ADMIN + "products"
    path = products + "/" + product["sku"]
    assert client.post(products, headers=user, json=product).status_code == 403
    draft = client.post(products, headers=admin, json=product).json()["data"]
    assert not draft["active"] and draft["version"] == 1

    def catalog():
        return client.get(BASE + "my-products", headers=user).json()["data"]["items"]

    def patch(version, **kw):
        return client.patch(path, headers=admin, json=dict(expected_version=version, **kw))

    assert all(p["sku"] != "pack-study" for p in catalog())
    assert client.post(BASE + "quotes", headers=user, json={"sku": "pack-study"}).status_code == 404
    assert patch(1, active=True, token_units=0).status_code == 400
    assert patch(1, active=True, featured=True, audience="existing_user").is_success
    assert all(p["sku"] != "pack-study" for p in catalog())
    assert patch(
        2, audience="all", purchase_limit_per_user=1, badge="春季", perks=["随时可用"]
    ).is_success
    item = catalog()[0]
    assert item["sku"] == "pack-study" and not item["limit_reached"] and item["badge"] == "春季"
    assert client.patch(path, headers=user, json={"title": "错误"}).status_code == 403
    assert patch(1, active=False).status_code == 409
    order = client.post(
        BASE + "manual-orders",
        headers=user,
        json=dict(sku="pack-study", idempotency_key="pack-user-1"),
    ).json()["data"]
    assert catalog()[0]["limit_reached"]
    assert patch(3, title="阅读包", badge="夏季", active=False).is_success
    old = client.get(BASE + "manual-orders/" + order["order_no"], headers=user).json()["data"]
    assert old["product"]["title"] == "加油包" and old["product"]["badge"] == "春季"
    assert old["amount_cents"] == 1000 and old["product"]["token_units"] == 300
    assert all(p["sku"] != "pack-study" for p in catalog())


def test_same_version_two_editors(client):
    admin, _ = accounts(client, "manual")
    barrier = Barrier(2)

    def save(title):
        barrier.wait(timeout=10)
        return client.patch(
            ADMIN + "products/" + SKU, headers=admin, json=dict(expected_version=1, title=title)
        )

    with ThreadPoolExecutor(2) as pool:
        results = list(pool.map(save, ["晨读", "晚读"]))
    assert sorted(r.status_code for r in results) == [200, 409]
    assert next(r.json()["data"]["version"] for r in results if r.is_success) == 2
