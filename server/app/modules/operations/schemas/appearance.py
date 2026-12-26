"""网站装修接口模型。"""

from typing import Any

from pydantic import BaseModel, Field


class ThemeInput(BaseModel):
    name: str = Field(default="", max_length=60)
    config: dict[str, Any]


class ThemePatch(BaseModel):
    name: str | None = Field(default=None, max_length=60)
    config: dict[str, Any] | None = None


class ThemePreview(BaseModel):
    config: dict[str, Any]
