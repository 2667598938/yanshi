"""定向公告输入模型。"""

from datetime import datetime
from typing import Literal

from pydantic import Field

from .account import Strict

Kind = Literal[
    "system",
    "update",
    "maintenance",
    "urgent",
    "security",
    "marketing",
    "benefit",
    "support",
    "custom",
]
Placement = Literal["top", "home", "message", "popup"]
ContentFormat = Literal["plain", "markdown", "html"]


class NoticeInput(Strict):
    send_inbox: bool = Field(default=True, strict=True)
    title: str = Field(min_length=1, max_length=100)
    content: str = Field(min_length=1, max_length=20000)
    content_format: ContentFormat = "plain"
    kind: Kind = "system"
    priority: int = Field(default=0, ge=0, le=1000)
    audience: Literal["all", "user", "vip", "new_user", "segment"] = "all"
    audience_value: list[int | str] = Field(default_factory=list)
    placements: list[Placement] = Field(default_factory=list)
    image_key: str = Field(default="", max_length=255)
    link: str = Field(default="", max_length=200)
    button_label: str = Field(default="", max_length=40)
    starts_at: datetime | None = None
    ends_at: datetime | None = None
    pinned: bool = False
    force: bool = False


class NoticePatch(Strict):
    send_inbox: bool | None = Field(default=None, strict=True)
    expected_version: int | None = Field(default=None, ge=1)
    title: str | None = Field(default=None, min_length=1, max_length=100)
    content: str | None = Field(default=None, min_length=1, max_length=20000)
    content_format: ContentFormat | None = None
    kind: Kind | None = None
    priority: int | None = Field(default=None, ge=0, le=1000)
    audience: Literal["all", "user", "vip", "new_user", "segment"] | None = None
    audience_value: list[int | str] | None = None
    placements: list[Placement] | None = None
    image_key: str | None = Field(default=None, max_length=255)
    link: str | None = Field(default=None, max_length=200)
    button_label: str | None = Field(default=None, max_length=40)
    starts_at: datetime | None = None
    ends_at: datetime | None = None
    pinned: bool | None = None
    force: bool | None = None
    status: Literal["draft", "published", "revoked"] | None = None
