"""帮助中心输入模型。"""

from pydantic import Field

from app.modules.account.schemas.account import Strict


class CategoryInput(Strict):
    name: str = Field(min_length=1, max_length=40)
    slug: str = Field(min_length=1, max_length=48)
    icon: str = Field(default="", max_length=32)
    description: str = Field(default="", max_length=200)
    sort_order: int = Field(default=0, ge=-1000, le=1000)
    enabled: bool = True


class CategoryPatch(Strict):
    name: str | None = Field(default=None, min_length=1, max_length=40)
    slug: str | None = Field(default=None, min_length=1, max_length=48)
    icon: str | None = Field(default=None, max_length=32)
    description: str | None = Field(default=None, max_length=200)
    sort_order: int | None = Field(default=None, ge=-1000, le=1000)
    enabled: bool | None = None


class ArticleInput(Strict):
    category_id: int
    title: str = Field(min_length=1, max_length=120)
    slug: str = Field(min_length=1, max_length=64)
    summary: str = Field(default="", max_length=240)
    content: str = Field(min_length=1, max_length=20000)
    content_format: str = Field(default="plain", pattern="^(plain|markdown|html)$")
    image_keys: list[str] = Field(default_factory=list, max_length=9)
    tags: list[str] = Field(default_factory=list, max_length=12)
    featured: bool = False
    sort_order: int = Field(default=0, ge=-1000, le=1000)


class ArticlePatch(Strict):
    category_id: int | None = None
    title: str | None = Field(default=None, min_length=1, max_length=120)
    slug: str | None = Field(default=None, min_length=1, max_length=64)
    summary: str | None = Field(default=None, max_length=240)
    content: str | None = Field(default=None, min_length=1, max_length=20000)
    content_format: str | None = Field(default=None, pattern="^(plain|markdown|html)$")
    image_keys: list[str] | None = Field(default=None, max_length=9)
    tags: list[str] | None = Field(default=None, max_length=12)
    featured: bool | None = None
    sort_order: int | None = Field(default=None, ge=-1000, le=1000)


class FeedbackInput(Strict):
    helpful: bool
    comment: str = Field(default="", max_length=500)


class FeedbackHandleInput(Strict):
    status: str = Field(min_length=1, max_length=12)
    note: str = Field(default="", max_length=500)


class FeedbackBulkInput(Strict):
    ids: list[int] = Field(min_length=1, max_length=100)
    status: str = Field(min_length=1, max_length=12)
    note: str = Field(default="", max_length=500)
