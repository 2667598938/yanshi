"""客服工单输入模型。"""

from typing import Literal

from pydantic import AwareDatetime, Field

from .account import Strict


class TicketInput(Strict):
    category: Literal["account", "learning", "ai", "payment", "membership", "other"] = "other"
    subject: str = Field(min_length=2, max_length=120)
    description: str = Field(min_length=4, max_length=2000)
    attachment_ids: list[int] = Field(default_factory=list, max_length=9)
    attachment_keys: list[str] = Field(default_factory=list, max_length=9)


class TicketReplyInput(Strict):
    body: str = Field(min_length=1, max_length=2000)
    internal: bool = False
    attachment_ids: list[int] = Field(default_factory=list, max_length=9)
    attachment_keys: list[str] = Field(default_factory=list, max_length=9)


class TicketRatingInput(Strict):
    rating: int = Field(ge=1, le=5)
    comment: str = Field(default="", max_length=500)


class TicketFollowUpInput(Strict):
    status: Literal["pending", "done"]
    note: str = Field(default="", max_length=500)


class TicketUpdateInput(Strict):
    status: Literal["open", "processing", "waiting_user", "resolved", "closed"] | None = None
    priority: Literal["low", "normal", "high"] | None = None
    assignee_id: int | None = Field(default=None, ge=0)


class ShiftInput(Strict):
    note: str = Field(default="", max_length=200)


class ScheduleInput(Strict):
    admin_id: int = Field(ge=1)
    starts_at: AwareDatetime
    ends_at: AwareDatetime
