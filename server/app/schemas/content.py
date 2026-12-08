"""资料区入参。"""

from pydantic import BaseModel, ConfigDict, Field, field_validator


class Strict(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)


def url_value(v: str) -> str:
    if not v.strip().startswith(("http://", "https://")):
        raise ValueError("链接必须以 http:// 或 https:// 开头")
    return v.strip()


class ResourceInput(Strict):
    title: str = Field(min_length=2, max_length=80)
    url: str = Field(min_length=8, max_length=600)
    code: str = Field(default="", max_length=20)
    category: str = Field(default="", max_length=20)
    intro: str = Field(default="", max_length=300)
    personal_note: str = Field(default="", max_length=1000)
    # P5：申请标记为精品。只是申请意愿，须经资源审核流批准后 is_premium
    # 才生效；审核前对外不显示精品、不产生付费提示。
    is_premium: bool = False

    _url = field_validator("url")(url_value)


class FavoriteState(Strict):
    favorited: bool
    expected_revision: int | None = Field(default=None, ge=0)


class ResourceUpdate(Strict):
    title: str | None = Field(default=None, min_length=2, max_length=80)
    url: str | None = Field(default=None, min_length=8, max_length=600)
    code: str | None = Field(default=None, max_length=20)
    category: str | None = Field(default=None, max_length=20)
    intro: str | None = Field(default=None, max_length=300)
    personal_note: str | None = Field(default=None, max_length=1000)
    # P5：True=申请精品（审核后生效），False=取消精品标记。
    is_premium: bool | None = None
    expected_revision: int | None = Field(default=None, ge=1)

    @field_validator("url")
    @classmethod
    def check_url(cls, v):
        if v is None:
            return v
        return url_value(v)
