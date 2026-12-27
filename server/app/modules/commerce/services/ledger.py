"""原单核对。在线和人工流水分表，不能用余额、当前套餐或别的订单补足。"""

from collections import defaultdict

from sqlalchemy import select

from app.errors import ApiError
from app.models import CommerceLedger
from app.models.operations import CommerceManualLedger


def evidence(order, rows):
    snapshot = order.product_snapshot
    if not isinstance(snapshot, dict):
        return "mismatch"
    kind = snapshot.get("kind")
    units = snapshot.get("days" if kind == "membership" else "token_units")
    if kind not in ("membership", "token") or type(units) is not int or units <= 0:
        return "mismatch"
    expected = {"cash": 0, kind: units}
    for row in rows:
        if (
            row.direction != "credit"
            or getattr(row, "refund_id", None) is not None
            or row.amount_cents != order.amount_cents
            or row.units != expected.pop(row.account, None)
        ):
            return "mismatch"
    return "missing" if expected else "matched"


def require_original(db, order, *, manual=False):
    model = CommerceManualLedger if manual else CommerceLedger
    rows = db.scalars(
        select(model)
        .where(model.order_id == order.id)
        .with_for_update()
        .execution_options(populate_existing=True)
    )
    if evidence(order, rows) != "matched":
        raise ApiError(409, 40901, "实收或权益流水缺失、重复或与原单不符，请人工对账")


def for_page(db, orders):
    orders = {order.id: order for order in orders}
    if not orders:
        return {}
    grouped = defaultdict(list)
    for row in db.scalars(select(CommerceLedger).where(CommerceLedger.order_id.in_(orders))):
        grouped[row.order_id].append(row)
    return {oid: evidence(order, grouped[oid]) for oid, order in orders.items()}
