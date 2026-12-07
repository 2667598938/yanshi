"""AI 入参。"""
from typing import Annotated, Literal, Optional
from pydantic import BaseModel, ConfigDict, Field, SecretStr, StringConstraints, UUID4, model_validator

Scene = Literal['general', 'kaoyan', 'essay', 'plan', 'review', 'interview']
Provider = Literal['deepseek', 'moonshot', 'zhipu', 'siliconflow', 'openai', 'custom',
                  'claude', 'gemini', 'qwen', 'doubao']


class ChatInput(BaseModel):
    model_config = ConfigDict(extra='forbid')

    scene: Scene = 'general'
    content: str = Field(min_length=1, max_length=4000)
    conversation_id: Optional[int] = None
    image_keys: list[str] = Field(default_factory=list, max_length=4)
    use_tools: bool = False
    use_search: bool = False
    context: Optional[dict] = None      # 复盘等场景附带的本地统计数据


class MistakeExtractInput(BaseModel):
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

    provider: Provider = 'deepseek'
    base_url: str = Field(default='', max_length=200)
    model: str = Field(default='', max_length=120)
    api_key: Optional[str] = Field(default=None, min_length=8, max_length=400)


class AIModelsInput(BaseModel):
    model_config = ConfigDict(extra='forbid', str_strip_whitespace=True)

    provider: Provider = 'deepseek'
    base_url: str = Field(default='', max_length=200)
    api_key: str = Field(default='', max_length=400)   # 留空则用已保存的 Key
    force_refresh: bool = False


PlatformName = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=100)]
BaseURL = Annotated[str, StringConstraints(min_length=1, max_length=350)]
ProviderModelID = Annotated[str, StringConstraints(min_length=1, max_length=200, pattern=r'^[^\x00-\x20\x7f]+$')]
Protocol = Literal['openai_compatible', 'anthropic']
Capability = Literal['text', 'vision', 'tools', 'reasoning']
Capabilities = Annotated[list[Capability], Field(max_length=4)]
ModelStatus = Literal['draft', 'published', 'unlisted', 'disabled']
ModelAccess = Literal['restricted', 'all']


class PlatformInput(BaseModel):
    model_config = ConfigDict(extra='forbid')


class PlatformPatch(PlatformInput):
    @model_validator(mode='after')
    def validate_fields(self):
        if not self.model_fields_set or any(getattr(self, field) is None for field in self.model_fields_set - {'supplier_rates', 'probe_max_cost_minor'}):
            raise ValueError('必须提供有效的变更字段')
        return self


class AIConnectionCreate(PlatformInput):
    name: PlatformName
    protocol: Protocol
    base_url: BaseURL
    api_key: Annotated[SecretStr, Field(min_length=1, max_length=4096)]
    enabled: bool = True


class AIConnectionPatch(PlatformPatch):
    name: PlatformName | None = None
    protocol: Protocol | None = None
    base_url: BaseURL | None = None
    api_key: Annotated[SecretStr, Field(min_length=1, max_length=4096)] | None = None
    enabled: bool | None = None


class AIKeyRotation(PlatformInput):
    api_key: Annotated[SecretStr, Field(min_length=1, max_length=4096)]


class AISupplierRates(PlatformInput):
    currency: Annotated[str, StringConstraints(pattern=r'^[A-Z]{3}$')]
    input_minor_per_million: int = Field(ge=0, le=1_000_000_000, strict=True)
    output_minor_per_million: int = Field(ge=0, le=1_000_000_000, strict=True)


class AIModelCreate(PlatformInput):
    connection_id: str
    provider_model_id: ProviderModelID
    name: PlatformName
    capabilities: Capabilities = Field(default_factory=list)
    supplier_rates: AISupplierRates | None = None
    probe_max_cost_minor: int | None = Field(default=None, ge=1, le=1_000_000_000, strict=True)


class AIModelPatch(PlatformPatch):
    name: PlatformName | None = None
    capabilities: Capabilities | None = None
    status: ModelStatus | None = None
    access: ModelAccess | None = None
    supplier_rates: AISupplierRates | None = None
    probe_max_cost_minor: int | None = Field(default=None, ge=1, le=1_000_000_000, strict=True)


class AIModelGrantInput(PlatformInput):
    allowed: bool


class AIProbeInput(PlatformInput):
    capability: Capability


class AIRoutingInput(PlatformInput):
    default_model_id: str | None
    fallback_model_id: str | None


class AIPlatformChatInput(PlatformInput):
    model_id: UUID4
    request_id: UUID4 | None = None
    scene: Scene = 'general'
    content: str | None = Field(default=None, min_length=1, max_length=4000)
    conversation_id: int | None = None
    image_keys: list[str] = Field(default_factory=list, max_length=4)
    use_tools: bool = False
    use_search: bool = False
    use_learning_records: bool = False
