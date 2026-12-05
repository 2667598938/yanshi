"""AI 入参。"""
from typing import Annotated, Literal, Optional
from pydantic import AfterValidator, BaseModel, ConfigDict, Field, WithJsonSchema

from ..services.ai_providers import DEFAULT_PROVIDER_ID, PROVIDERS

Scene = Literal['general', 'kaoyan', 'essay', 'plan', 'review', 'interview']
def _known_provider(value: str) -> str:
    if value not in PROVIDERS:
        raise ValueError("未知 AI 服务商")
    return value


Provider = Annotated[
    str,
    AfterValidator(_known_provider),
    WithJsonSchema({"type": "string", "enum": list(PROVIDERS)}),
]


class PlatformModelTarget(BaseModel):
    model_config = ConfigDict(extra='forbid')

    connection_id: str = Field(min_length=1, max_length=36)
    upstream_model_id: str = Field(min_length=1, max_length=200)
    upstream_version: str = Field(max_length=128)


class AIModelSelection(BaseModel):
    model_config = ConfigDict(extra='forbid')

    source: Literal['user_byok', 'platform'] | None = None
    platform_model: PlatformModelTarget | None = None


class ChatInput(AIModelSelection):
    model_config = ConfigDict(extra='forbid')

    scene: Scene = 'general'
    content: str = Field(min_length=1, max_length=4000)
    conversation_id: Optional[int] = None
    image_keys: list[str] = Field(default_factory=list, max_length=4)
    use_tools: bool = False
    use_search: bool = False
    context: Optional[dict] = None      # 复盘等场景附带的本地统计数据


class MistakeExtractInput(AIModelSelection):
    model_config = ConfigDict(extra='forbid', str_strip_whitespace=True)
    image_key: str = Field(min_length=1, max_length=200)


class MistakeExtraction(BaseModel):
    model_config = ConfigDict(extra='forbid', str_strip_whitespace=True)
    content: str = Field(min_length=1, max_length=4000)
    reason: Literal['calc', 'concept', 'review', 'method', 'careless', 'other'] = 'other'


class ConversationCreate(BaseModel):
    model_config = ConfigDict(extra='forbid', str_strip_whitespace=True)

    title: str = Field(default='新对话', max_length=80)
    scene: Scene = 'general'


class ConversationUpdate(BaseModel):
    model_config = ConfigDict(extra='forbid', str_strip_whitespace=True)

    title: str = Field(min_length=1, max_length=80)


class AIPreferencesInput(BaseModel):
    model_config = ConfigDict(extra='forbid')
    context_turns: int = Field(ge=0, le=50)


class AIKeyInput(BaseModel):
    # None = 未指定：由服务端按服务商自动探测（见 save_key）；显式 true/false 为手动改写。
    supports_images: Optional[bool] = None
    supports_tools: Optional[bool] = None
    model_config = ConfigDict(extra='forbid', str_strip_whitespace=True)

    provider: Provider = DEFAULT_PROVIDER_ID
    base_url: str = Field(default='', max_length=200)
    model: str = Field(default='', max_length=120)
    api_key: Optional[str] = Field(default=None, min_length=8, max_length=400)


class AIModelsInput(BaseModel):
    model_config = ConfigDict(extra='forbid', str_strip_whitespace=True)

    provider: Provider = DEFAULT_PROVIDER_ID
    base_url: str = Field(default='', max_length=200)
    api_key: str = Field(default='', max_length=400)   # 留空则用已保存的 Key
    force_refresh: bool = False
