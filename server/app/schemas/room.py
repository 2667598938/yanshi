"""自习室入参。"""

from datetime import date
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field


class HeartbeatInput(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    status: Literal["offline", "online", "idle", "focusing", "resting", "away"]
    subject_client_id: str = Field(default="", max_length=500)
    task_client_id: str = Field(default="", max_length=500)
    focus_session_id: str = Field(default="", max_length=500)
    subject_name: str = Field(default="", max_length=100)
    activity_type: str = Field(default="", max_length=20)
    mode: str = Field(default="", max_length=12)
    focus_started_at: int | None = Field(default=None, ge=0)
    # Display only; learning totals are still derived from validated session facts.
    focus_elapsed_sec: int | None = Field(default=None, ge=0, le=10800)


class RoomSharingInput(BaseModel):
    model_config = ConfigDict(extra="forbid")

    revision: str = Field(pattern=r"^[a-f0-9]{32}$")
    fields: set[
        Literal["subject", "task", "clock", "today", "week", "streak", "ranking", "history"]
    ]
    days: int = Field(ge=1, le=365, strict=True)
    history_from: date | None = None
    history_to: date | None = None


class MessageInput(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    content: str = Field(min_length=1, max_length=500)


class GoalInput(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    target_school: str = Field(default="", max_length=80)
    target_score: str = Field(default="", max_length=80)
    words: str = Field(default="", max_length=200)


class RoomCreate(BaseModel):
    accept_sharing: bool = False
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    name: str = Field(min_length=2, max_length=20)
    room_type: Literal["text_room", "av_room"] = "text_room"
    capacity: Literal[6, 20, 25, 50, 100] | None = None
    media_mode: Literal["mesh", "sfu"] = "mesh"
    intro: str = Field(default="", max_length=200)
    visibility: Literal["public", "private"] = "private"


class RoomUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    name: str | None = Field(default=None, min_length=2, max_length=20)
    intro: str | None = Field(default=None, max_length=200)
    visibility: Literal["public", "private"] | None = None
    room_type: Literal["text_room", "av_room"] | None = None
    capacity: Literal[6, 20, 25, 50, 100] | None = None
    media_mode: Literal["mesh", "sfu"] | None = None


class RoomJoin(BaseModel):
    accept_sharing: bool = False
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    code: str = Field(default="", max_length=32)


class RoomApplyInput(BaseModel):
    accept_sharing: bool = False
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    message: str = Field(default="", max_length=200)


class ApplyReviewInput(BaseModel):
    model_config = ConfigDict(extra="forbid")

    approve: bool


class TransferRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    to_account: int = Field(ge=1, le=2147483647, strict=True)
    expected_revision: int = Field(ge=0, le=2147483647, strict=True)


class TransferDecision(BaseModel):
    model_config = ConfigDict(extra="forbid")
    expected_revision: int = Field(ge=1, le=2147483647, strict=True)
