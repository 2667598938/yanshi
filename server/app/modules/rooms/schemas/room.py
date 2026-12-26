"""自习室入参。"""

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field


class HeartbeatInput(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    status: Literal["offline", "online", "idle", "focusing", "resting", "away"]
    subject_client_id: str = Field(default="", max_length=500)
    subject_name: str = Field(default="", max_length=100)
    activity_type: str = Field(default="", max_length=20)
    mode: str = Field(default="", max_length=12)
    focus_started_at: int | None = Field(default=None, ge=0)
    # Display only; learning totals are still derived from validated session facts.
    focus_elapsed_sec: int | None = Field(default=None, ge=0, le=10800)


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


class TransferInput(BaseModel):
    model_config = ConfigDict(extra="forbid")
    recipient_id: int = Field(gt=0, le=2147483647, strict=True)


class TransferDecision(BaseModel):
    model_config = ConfigDict(extra="forbid")
    revision: int = Field(gt=0, le=2147483647, strict=True)
