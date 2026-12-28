"""院校库入参。"""

from typing import Annotated

from pydantic import BaseModel, ConfigDict, Field


class SchoolInput(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    key: str = Field(min_length=1, max_length=32, pattern=r"^[a-zA-Z0-9_-]+$")
    name: str = Field(min_length=1, max_length=80)
    short: str = Field(default="", max_length=40)
    logo_key: str = Field(default="", max_length=255)
    album_keys: list[str] = Field(default_factory=list)
    sort_order: int = 0
    info: dict = Field(default_factory=dict)


class SchoolUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    name: str = Field(default="", max_length=80)
    short: str = Field(default="", max_length=40)
    logo_key: str | None = Field(default=None, max_length=255)
    album_keys: list[str] | None = Field(default=None)
    sort_order: int | None = None
    info: dict | None = None
    expected_updated_at: str | None = Field(default=None, max_length=40)


class SchoolAlbumAppend(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    album_keys: list[Annotated[str, Field(min_length=1, max_length=255)]] = Field(min_length=1)
