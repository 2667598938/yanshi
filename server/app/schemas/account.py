import re
from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

EMAIL_RE = re.compile(r"^[^\s@<>]+@[^\s@<>]+\.[a-z]{2,}$")
PHONE_RE = re.compile(r"^1[3-9][0-9]{9}$")


def phone_value(v: str) -> str:
    if not PHONE_RE.fullmatch(v):
        raise ValueError("手机号格式不正确")
    return v


class Strict(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)


def email_value(v: str) -> str:
    v = v.lower()
    if not EMAIL_RE.fullmatch(v):
        raise ValueError("邮箱格式不正确")
    return v


def password_value(v: str) -> str:
    if (
        len(v.encode()) > 72
        or not re.search(r"[a-zA-Z]", v)
        or not re.search(r"[0-9]", v)
        or not (8 <= len(v) <= 64)
    ):
        raise ValueError("密码需 8-64 位且包含字母和数字")
    return v


class EmailCodeInput(Strict):
    email: str = Field(max_length=254)
    scene: Literal["register", "reset", "login"] = "register"

    _email = field_validator("email")(email_value)


class RegisterInput(Strict):
    email: str = Field(max_length=254)
    code: str = Field(pattern=r"^\d{6}$")
    password: str = Field(min_length=8, max_length=64)
    nickname: str = Field(min_length=2, max_length=40)
    invite_code: str = Field(default="", max_length=32)
    accepted_terms: bool = False

    _email = field_validator("email")(email_value)
    _password = field_validator("password")(password_value)


class EmailLoginInput(Strict):
    email: str = Field(max_length=254)
    code: str = Field(pattern=r"^\d{6}$")
    nickname: str = Field(default="", max_length=40)
    accepted_terms: bool = False
    remember: bool = True

    _email = field_validator("email")(email_value)


class LoginInput(Strict):
    email: str = Field(max_length=254)
    password: str = Field(min_length=1, max_length=72)
    remember: bool = True

    _email = field_validator("email")(email_value)


class TokenInput(Strict):
    # 兼容旧客户端；浏览器优先使用 httpOnly Cookie 中的 refresh token
    refresh_token: str = Field(default="", max_length=4000)


class ProfileUpdate(Strict):
    nickname: str | None = Field(default=None, min_length=2, max_length=40)
    target_school: str | None = Field(default=None, max_length=32)
    signature: str | None = Field(default=None, max_length=80)
    figure_id: str | None = Field(default=None, max_length=24)
    daily_goal_min: int | None = Field(default=None, ge=1, le=1440)
    exam_date: str | None = Field(default=None, max_length=10)
    notify_enabled: bool | None = None
    privacy_mode: bool | None = None
    is_private_mode: bool | None = None
    custom_motto: str | None = Field(default=None, max_length=500)
    onboarding_state: str | None = Field(default=None, max_length=16)

    @field_validator("daily_goal_min", mode="before")
    @classmethod
    def reject_boolean_goal(cls, value):
        if isinstance(value, bool):
            raise ValueError("每日目标不能为布尔值")
        return value

    @field_validator("exam_date")
    @classmethod
    def valid_exam_date(cls, value):
        if value:
            parsed = datetime.strptime(value, "%Y-%m-%d")
            if parsed.strftime("%Y-%m-%d") != value:
                raise ValueError("考试日期格式应为YYYY-MM-DD")
        return value

    @field_validator("onboarding_state")
    @classmethod
    def valid_onboarding_state(cls, value):
        if value and value not in {"", "skipped", "done"}:
            raise ValueError("新手引导状态无效")
        return value


class ErrorTypeInput(Strict):
    name: str = Field(min_length=1, max_length=20)


class PhoneCodeInput(Strict):
    phone: str = Field(max_length=20)

    _phone = field_validator("phone")(phone_value)


class PhoneVerifyInput(Strict):
    accepted_terms: bool = False
    phone: str = Field(max_length=20)
    code: str = Field(pattern=r"^[0-9]{6}$")

    _phone = field_validator("phone")(phone_value)


class OAuthTicketInput(Strict):
    confirm_link: bool = Field(default=False, strict=True)
    password: str | None = Field(default=None, min_length=1, max_length=72)
    ticket: str = Field(min_length=8, max_length=128)


class ChangePasswordInput(Strict):
    old_password: str = Field(max_length=72)
    new_password: str = Field(min_length=8, max_length=64)

    _new = field_validator("new_password")(password_value)


class ResetVerifyInput(Strict):
    email: str = Field(max_length=254)
    code: str = Field(pattern=r"^\d{6}$")
    password: str = Field(min_length=8, max_length=64)

    _email = field_validator("email")(email_value)
    _password = field_validator("password")(password_value)


class AdminCreateMember(Strict):
    email: str = Field(max_length=254)
    nickname: str = Field(min_length=2, max_length=40)
    password: str = Field(min_length=8, max_length=64)

    _email = field_validator("email")(email_value)
    _password = field_validator("password")(password_value)


class InviteCreate(Strict):
    kind: Literal["register_only", "vip_only"] | None = None

    @model_validator(mode="after")
    def coherent_kind(self):
        inferred = "vip_only" if self.vip_days else "register_only"
        if self.kind is not None and self.kind != inferred:
            raise ValueError("邀请码类型与附赠天数不一致")
        self.kind = inferred
        return self

    remark: str = Field(default="", max_length=200)
    expires_days: int | None = Field(default=None, ge=1, le=365)
    vip_days: int | None = Field(default=None, ge=0, le=3650)


class VipRedeemInput(Strict):
    code: str = Field(min_length=1, max_length=32)


class FeatureRequestInput(Strict):
    feature: Literal["ai", "materials", "room", "other"]
    reason: str = Field(min_length=5, max_length=500)


class FeatureRequestReview(Strict):
    action: Literal["approve", "reject"]
    note: str = Field(default="", max_length=300)


class AdminMemberUpdate(Strict):
    nickname: str | None = Field(default=None, min_length=2, max_length=40)
    target_school: str | None = Field(default=None, max_length=32)
    daily_goal_min: int | None = Field(default=None, ge=1, le=1440)
    status: Literal["active", "banned"] | None = None
    vip_action: Literal["grant", "renew", "revoke", "permanent", "set_expiry"] | None = None
    vip_days: int | None = Field(default=None, ge=1, le=3650)
    vip_until: datetime | None = None
    note: str | None = Field(default=None, max_length=300)


class AdminResetPassword(Strict):
    new_password: str = Field(min_length=8, max_length=64)

    _new = field_validator("new_password")(password_value)


class AnnouncementInput(Strict):
    content: str = Field(min_length=1, max_length=1000)


class AnnouncementUpdate(Strict):
    expected_revision: int | None = Field(default=None, ge=1)
    content: str | None = Field(default=None, min_length=1, max_length=1000)
    is_active: bool | None = None
