"""用户分群输入模型。"""

from pydantic import Field

from app.modules.account.schemas.account import Strict


class SegmentInput(Strict):
    code: str = Field(min_length=1, max_length=48)
    name: str = Field(min_length=1, max_length=60)
    description: str = Field(default="", max_length=300)
    rules: dict = Field(default_factory=dict)
    enabled: bool = True


class SegmentPatch(Strict):
    code: str | None = Field(default=None, min_length=1, max_length=48)
    name: str | None = Field(default=None, min_length=1, max_length=60)
    description: str | None = Field(default=None, max_length=300)
    rules: dict | None = None
    enabled: bool | None = None


class SegmentPreview(Strict):
    rules: dict = Field(default_factory=dict)
