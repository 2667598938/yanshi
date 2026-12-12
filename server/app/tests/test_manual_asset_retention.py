"""Synthetic temporary SQLite only; mocked storage never deletes an object."""

from datetime import timedelta

from sqlalchemy import select

from app.models import Attachment
from app.models.operations import CommerceManualOrder, OperationContact
from app.services.image_storage import ImageStorage
from app.tests.conftest import login
from app.tests.test_operations import h, member, setup_contact
from app.time import utcnow


def test_manual_order_and_contact_references_survive_orphan_sweep(client, monkeypatch):
    admin = login(client, "admin@test.com", "Admin2028")
    ah = h(admin["access_token"])
    buyer = member(client, ah, email="retention@test.invalid")
    bh = h(buyer["access_token"])
    contact = setup_contact(client, ah)

    def asset(db, kind, who, number):
        key = f"{kind}/{who}/{number:032x}.jpg"
        db.add(Attachment(object_key=key, storage_backend="local", uploader_id=who,
                          biz_type=kind, content_type="image/jpeg", size_bytes=10,
                          created_at=utcnow() - timedelta(hours=25)))
        return key

    with client.app.state.session_factory() as db:
        proofs = [asset(db, "proof", buyer["user"]["id"], i) for i in (1, 2)]
        unused = asset(db, "proof", buyer["user"]["id"], 3)
        old_qr, current_qr = [asset(db, "ops", admin["user"]["id"], i) for i in (4, 5)]
        db.get(OperationContact, contact["id"]).qr_key = old_qr
        db.commit()
    for i, proof in enumerate(proofs):
        order = client.post("/api/v1/commerce/manual-orders", headers=bh,
                            json={"sku": "vip_monthly", "idempotency_key": f"retention-{i}"})
        assert order.status_code == 200, order.text
        number = order.json()["data"]["order_no"]
        response = client.post(f"/api/v1/commerce/manual-orders/{number}/proof", headers=bh,
                               json={"proof_keys": [proof], "note": "synthetic"})
        assert response.status_code == 200
        assert response.json()["data"]["status"] == "awaiting_review"
        if i:
            # Historical state for a read/GC test, not a payment event.
            with client.app.state.session_factory() as db:
                db.scalar(select(CommerceManualOrder).where(
                    CommerceManualOrder.order_no == number)).status = "fulfilled"
                db.commit()
    with client.app.state.session_factory() as db:
        contact_row = db.get(OperationContact, contact["id"])
        contact_row.qr_key, contact_row.active = current_qr, 0
        db.commit()
    deleted = []
    monkeypatch.setattr(ImageStorage, "delete", lambda self, key: deleted.append(key))
    for headers, count in [(bh, 1), (ah, 0)]:
        summary = client.get("/api/v1/attachments/storage", headers=headers)
        assert summary.status_code == 200
        assert summary.json()["data"]["orphan_count"] == count
        result = client.post("/api/v1/attachments/reclaim", headers=headers)
        assert result.status_code == 503 and result.json()["data"] is None
    assert not deleted
    with client.app.state.session_factory() as db:
        remaining = set(db.scalars(select(Attachment.object_key)))
        assert remaining == {*proofs, unused, old_qr, current_qr}
