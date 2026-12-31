"""Admission for credit spending. Test fixtures alone may use the fixed tariff."""

from datetime import UTC

from pydantic import AwareDatetime, BaseModel, ConfigDict, Field

from ..errors import ApiError
from ..models.ai import AIPlatformModel, AIWalletRun
from ..schemas.ai import AISupplierRates
from ..time import utcnow
from . import ai_model_governance, ai_supplier_budget

# An empty history and the shortest nonempty UTF-8 message in the general scene.
TEXT_REQUEST_OVERHEAD_BYTES = 128
MIN_TEXT_INPUT_BYTES = TEXT_REQUEST_OVERHEAD_BYTES + 1


class PublishedPrice(BaseModel):
    model_config = ConfigDict(extra="forbid")
    version: str = Field(min_length=1)
    effective_at: AwareDatetime
    input_units_per_million: int = Field(ge=0, le=10**9, strict=True)
    output_units_per_million: int = Field(ge=0, le=10**9, strict=True)
    max_output: int = Field(ge=1, le=4096, strict=True)


def require_price(settings, model, at, *, snapshot=None):
    if settings.environment == "test":
        return
    if not settings.ai_isolated_wallet_ready or settings.ai_isolated_free_enabled:
        raise ApiError(409, 40928, "当前未开放额度消费，原余额保留")
    try:
        published = model.user_credit_pricing["published"]
        price = PublishedPrice.model_validate(published)
        AISupplierRates.model_validate(model.supplier_rates)
        if (
            price.effective_at.tzinfo is None
            or price.effective_at.astimezone(UTC).replace(tzinfo=None) > at
        ):
            raise ValueError
        if snapshot is not None and any(
            snapshot.get(k) != published[k] for k in PublishedPrice.model_fields
        ):
            raise ApiError(409, 40923, "报价已失效，请重新获取报价", detail="quote_stale")
    except (ValueError, KeyError, TypeError) as exc:
        raise ApiError(
            409, 40928, "模型价目或成本费率不可用，请重新报价", detail="pricing_invalid"
        ) from exc


def check_estimate(db, model, size, at):
    settings = db.info["settings"]
    if settings.environment == "test":
        return
    require_price(settings, model, at)
    estimate = AIWalletRun(
        model_id=model.id,
        policy={
            "supplier_rates": model.supplier_rates,
            "input_max": size,
            "max_output": model.user_credit_pricing["published"]["max_output"],
        },
    )
    ai_supplier_budget.check_cost(db, estimate, model.connection_id, at)


def usable(db, model, at):
    try:
        check_estimate(db, model, MIN_TEXT_INPUT_BYTES, at)
        return True
    except ApiError:
        return False


def require_purchase(db, settings, user_id):
    if settings.environment == "test":
        return
    if settings.ai_isolated_wallet_ready and not settings.ai_isolated_free_enabled:
        ai_model_governance.lock_configuration(db)
        at = utcnow()
        for item in ai_model_governance.catalog(db, user_id)["models"]:
            if "text" in item["capabilities"] and usable(
                db, db.get(AIPlatformModel, item["id"]), at
            ):
                return
    raise ApiError(409, 40928, "当前没有可消费额度的文本模型，暂不可购买，原余额保留")


def credit_status(db, user_id):
    """A read-only indication for a minimal text request, never a reservation."""
    settings = db.info["settings"]
    if not settings.ai_isolated_wallet_ready:
        return {"reason": "wallet_disabled", "models": []}
    if settings.ai_isolated_free_enabled:
        return {"reason": "free_mode", "models": []}
    at = utcnow()
    models = []
    for item in ai_model_governance.catalog(db, user_id)["models"]:
        if "text" not in item["capabilities"]:
            continue
        model = db.get(AIPlatformModel, item["id"])
        reason = None
        if model is None:
            continue
        try:
            check_estimate(db, model, MIN_TEXT_INPUT_BYTES, at)
        except ApiError as exc:
            reason = exc.detail or ("budget_exhausted" if exc.code == 42928 else "budget_invalid")
        models.append({"model_id": item["id"], "reason": reason, "credit_quotable": reason is None})
    reason = (
        None
        if any(m["credit_quotable"] for m in models)
        else (models[0]["reason"] if models else "no_model")
    )
    return {"reason": reason, "models": models}
