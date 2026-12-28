"""AI 入参。"""

from typing import Annotated, Literal

from pydantic import (
    UUID4,
    BaseModel,
    ConfigDict,
    Field,
    SecretStr,
    StringConstraints,
    model_validator,
)

Scene = Literal["general", "kaoyan", "essay", "plan", "review", "interview"]
Provider = Literal[
    "deepseek",
    "moonshot",
    "zhipu",
    "siliconflow",
    "openai",
    "custom",
    "claude",
    "gemini",
    "qwen",
    "doubao",
]


class ChatInput(BaseModel):
    model_config = ConfigDict(extra="forbid")

    scene: Scene = "general"
    content: str = Field(min_length=1, max_length=4000)
    conversation_id: int | None = None
    image_keys: list[str] = Field(default_factory=list, max_length=4)
    use_tools: bool = False
    use_search: bool = False
    context: dict | None = None  # 复盘等场景附带的本地统计数据


class MistakeExtractInput(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    image_key: str = Field(min_length=1, max_length=200)


class MistakeExtraction(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    content: str = Field(min_length=1, max_length=4000)
    reason: Literal["calc", "concept", "review", "method", "careless", "other"] = "other"


class ConversationCreate(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    title: str = Field(default="新对话", max_length=80)
    scene: Scene = "general"


class ConversationBranchCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    message_id: int = Field(gt=0, strict=True)
    request_id: UUID4


class ConversationUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    title: str = Field(min_length=1, max_length=80)


class AIPreferencesInput(BaseModel):
    model_config = ConfigDict(extra="forbid")
    context_turns: int = Field(ge=0, le=50)


class AIKeyInput(BaseModel):
    # None = 未指定：由服务端按服务商自动探测（见 save_key）；显式 true/false 为手动改写。
    supports_images: bool | None = None
    supports_tools: bool | None = None
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    provider: Provider = "deepseek"
    base_url: str = Field(default="", max_length=200)
    model: str = Field(default="", max_length=120)
    api_key: str | None = Field(default=None, min_length=8, max_length=400)


class AIModelsInput(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    provider: Provider = "deepseek"
    base_url: str = Field(default="", max_length=200)
    api_key: str = Field(default="", max_length=400)  # 留空则用已保存的 Key
    force_refresh: bool = False


PlatformName = Annotated[
    str, StringConstraints(strip_whitespace=True, min_length=1, max_length=100)
]
BaseURL = Annotated[str, StringConstraints(min_length=1, max_length=350)]
ProviderModelID = Annotated[
    str, StringConstraints(min_length=1, max_length=200, pattern=r"^[^\x00-\x20\x7f]+$")
]
Protocol = Literal["openai_compatible", "anthropic"]
AIRequestProfile = Literal["standard", "completion_tokens", "completion_tokens_no_thinking"]
Capability = Literal["text", "vision", "tools", "reasoning", "stream_text"]
Capabilities = Annotated[list[Capability], Field(max_length=5)]
ModelStatus = Literal["draft", "published", "unlisted", "disabled"]
ModelAccess = Literal["restricted", "all"]
CurrencyCode = Annotated[str, StringConstraints(pattern=r"^[A-Z]{3}$")]
PriceDecimal = Annotated[
    str, StringConstraints(pattern=r"^(?:0|[1-9][0-9]{0,8})(?:\.[0-9]{1,8})?$")
]


class PlatformInput(BaseModel):
    model_config = ConfigDict(extra="forbid")


class PlatformPatch(PlatformInput):
    @model_validator(mode="after")
    def validate_fields(self):
        nullable = {"supplier_rates", "probe_max_cost_minor", "supplier_pricing_draft"}
        if not self.model_fields_set or any(
            getattr(self, field) is None for field in self.model_fields_set - nullable
        ):
            raise ValueError("必须提供有效的变更字段")
        return self


class AITrafficPolicy(PlatformInput):
    requests_per_minute: int = Field(default=0, ge=0, le=1_000_000, strict=True)
    failure_threshold: int = Field(default=0, ge=0, le=100, strict=True)
    cooldown_seconds: int = Field(default=60, ge=1, le=86400, strict=True)


class AIConnectionCreate(PlatformInput):
    traffic_policy: AITrafficPolicy = Field(default_factory=AITrafficPolicy)
    name: PlatformName
    protocol: Protocol
    base_url: BaseURL
    api_key: Annotated[SecretStr, Field(min_length=1, max_length=4096)]
    enabled: bool = True
    request_profile: AIRequestProfile = "standard"


class AIConnectionPatch(PlatformPatch):
    traffic_policy: AITrafficPolicy | None = None
    name: PlatformName | None = None
    protocol: Protocol | None = None
    base_url: BaseURL | None = None
    api_key: Annotated[SecretStr, Field(min_length=1, max_length=4096)] | None = None
    enabled: bool | None = None
    request_profile: AIRequestProfile | None = None


class AIKeyRotation(PlatformInput):
    api_key: Annotated[SecretStr, Field(min_length=1, max_length=4096)]


class AISupplierRates(PlatformInput):
    currency: CurrencyCode
    input_minor_per_million: int = Field(ge=0, le=1_000_000_000, strict=True)
    output_minor_per_million: int = Field(ge=0, le=1_000_000_000, strict=True)


class AIPricingTier(PlatformInput):
    condition: (
        Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=200)]
        | None
    ) = None
    input: PriceDecimal | None = None
    output: PriceDecimal | None = None
    cache_read: PriceDecimal | None = None
    cache_write: PriceDecimal | None = None
    cache_write_1h: PriceDecimal | None = None
    per_request: PriceDecimal | None = None


class AICreditConversion(PlatformInput):
    currency: CurrencyCode
    currency_per_credit: PriceDecimal


class AISupplierPricingDraft(PlatformInput):
    basis: Literal["per_million_tokens", "per_request"]
    unit: CurrencyCode | Literal["platform_credit"]
    tiers: Annotated[list[AIPricingTier], Field(min_length=1, max_length=12)]
    group: PlatformName | None = None
    group_multiplier: PriceDecimal | None = None
    credit_conversion: AICreditConversion | None = None
    source: (
        Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=350)]
        | None
    ) = None

    @model_validator(mode="after")
    def validate_prices(self):
        if self.unit != "platform_credit" and self.credit_conversion is not None:
            raise ValueError("仅站内额度价格可填写充值换算")
        conditions = {tier.condition for tier in self.tiers}
        if len(self.tiers) > 1 and (None in conditions or len(conditions) != len(self.tiers)):
            raise ValueError("多档费率必须明确且分别填写适用条件")
        for tier in self.tiers:
            token_rates = (
                tier.input,
                tier.output,
                tier.cache_read,
                tier.cache_write,
                tier.cache_write_1h,
            )
            if self.basis == "per_request" and (
                tier.per_request is None or any(rate is not None for rate in token_rates)
            ):
                raise ValueError("按次费率必须填写每次价格")
            if self.basis == "per_million_tokens" and (
                tier.input is None or tier.output is None or tier.per_request is not None
            ):
                raise ValueError("按 Token 费率必须填写输入和输出价格")
        return self


class AIModelCreate(PlatformInput):
    connection_id: str
    provider_model_id: ProviderModelID
    name: PlatformName
    capabilities: Capabilities = Field(default_factory=list)
    supplier_rates: AISupplierRates | None = None
    supplier_pricing_draft: AISupplierPricingDraft | None = None
    probe_max_cost_minor: int | None = Field(default=None, ge=1, le=1_000_000_000, strict=True)


class AIModelPatch(PlatformPatch):
    name: PlatformName | None = None
    capabilities: Capabilities | None = None
    status: ModelStatus | None = None
    access: ModelAccess | None = None
    supplier_rates: AISupplierRates | None = None
    supplier_pricing_draft: AISupplierPricingDraft | None = None
    probe_max_cost_minor: int | None = Field(default=None, ge=1, le=1_000_000_000, strict=True)


class AIModelGrantInput(PlatformInput):
    allowed: bool


class AIProbeInput(PlatformInput):
    capability: Capability
    max_output_tokens: int | None = Field(default=None, strict=True, ge=32, le=256)

    @model_validator(mode="after")
    def text_limit_only(self):
        if self.max_output_tokens is not None and self.capability not in {"text", "stream_text"}:
            raise ValueError("仅文本或流式文本探测允许设置输出上限")
        return self


StatementReference = Annotated[str, StringConstraints(pattern=r"^[A-Za-z0-9_.:-]{1,128}$")]


class AIStatementEntryInput(PlatformInput):
    statement_ref: StatementReference
    line_ref: StatementReference
    provider_request_id: StatementReference
    currency: CurrencyCode
    amount_minor: int = Field(ge=0, le=1_000_000_000_000, strict=True)


class AIRoutingInput(PlatformInput):
    default_model_id: str | None
    fallback_model_id: str | None


PLATFORM_MESSAGE_CHARS = 32_000


class AIPlatformChatInput(PlatformInput):
    model_id: UUID4 | Literal["auto"]
    request_id: UUID4 | None = None
    scene: Scene = "general"
    content: str | None = Field(default=None, min_length=1, max_length=PLATFORM_MESSAGE_CHARS)
    conversation_id: int | None = None
    image_keys: list[str] = Field(default_factory=list, max_length=4)
    use_tools: bool = False
    use_search: bool = False
    use_learning_records: bool = False


class AIWalletRunInput(AIPlatformChatInput):
    quote_id: UUID4 | None = None
