"""AI 会话与消息（v0.3-e）：Key 只在服务端，前端不接触。"""

from sqlalchemy import (
    JSON,
    BigInteger,
    Boolean,
    CheckConstraint,
    Column,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
    literal,
)
from sqlalchemy.ext.hybrid import hybrid_method
from sqlalchemy.types import TypeDecorator

from ..database import Base
from ..time import utcnow


def now():
    return utcnow()


class AIConversation(Base):
    __tablename__ = "ai_conversations"

    id = Column(Integer, primary_key=True)
    user_id = Column(ForeignKey("users.id"), nullable=False, index=True)
    title = Column(String(80), default="新对话", server_default="新对话")
    busy_until = Column(DateTime)
    request_token = Column(String(64))
    scene = Column(String(20), default="general", server_default="general", nullable=False)
    created_at = Column(DateTime, default=now, nullable=False)
    updated_at = Column(DateTime, default=now, nullable=False, index=True)


class AIMessage(Base):
    __tablename__ = "ai_messages"
    __table_args__ = (Index("ix_ai_messages_convo_id", "conversation_id", "id"),)

    id = Column(Integer, primary_key=True)
    conversation_id = Column(ForeignKey("ai_conversations.id"), nullable=False)
    image_keys = Column(Text, nullable=False, default="[]", server_default="[]")
    tool_trace = Column(Text, nullable=False, default="{}", server_default="{}")
    role = Column(String(12), nullable=False)  # user | assistant
    content = Column(Text, nullable=False)
    prompt_tokens = Column(Integer)
    completion_tokens = Column(Integer)
    latency_ms = Column(Integer)
    created_at = Column(DateTime, default=now, nullable=False)


class AIConversationBranch(Base):
    __tablename__ = "ai_conversation_branches"
    __table_args__ = (UniqueConstraint("parent_id", "request_id"),)

    conversation_id = Column(
        ForeignKey("ai_conversations.id", ondelete="CASCADE"), primary_key=True
    )
    parent_id = Column(ForeignKey("ai_conversations.id", ondelete="SET NULL"))
    message_id = Column(ForeignKey("ai_messages.id", ondelete="SET NULL"))
    request_id = Column(String(36), nullable=False)


class AIInheritedMessage(Base):
    __tablename__ = "ai_inherited_messages"

    conversation_id = Column(
        ForeignKey("ai_conversations.id", ondelete="CASCADE"), primary_key=True
    )
    message_id = Column(
        ForeignKey("ai_messages.id", ondelete="CASCADE"), primary_key=True, index=True
    )


class RetiredPersonalCipher(TypeDecorator):
    """Keep legacy storage intact but never project its secret into ORM reads.

    A restored backup must be just as inert as an existing installation.
    Platform connection ciphertext uses a separate, ordinary Text column.
    """

    impl = Text
    cache_ok = True

    def column_expression(self, column):
        return literal("[retired-personal-credential]", type_=Text())


class UserAIKey(Base):
    """退役个人凭据仅允许本人查询存在状态或删除，不迁入平台渠道。"""

    __tablename__ = "user_ai_keys"

    user_id = Column(ForeignKey("users.id"), primary_key=True)
    supports_images = Column(Boolean, nullable=False, default=False, server_default="0")
    supports_tools = Column(Boolean, nullable=False, default=False, server_default="0")
    provider = Column(String(24), nullable=False, default="deepseek")
    base_url = Column(String(200), nullable=False, default="")
    model = Column(String(120), default="", server_default="")
    key_cipher = Column(RetiredPersonalCipher(), nullable=False)
    key_mask = Column(String(40), nullable=False, default="", server_default="")
    updated_at = Column(DateTime, default=now, nullable=False)


class AIUsageDaily(Base):
    __tablename__ = "ai_usage_daily"
    user_id = Column(ForeignKey("users.id"), primary_key=True)
    day = Column(String(10), primary_key=True)
    requests = Column(Integer, nullable=False, default=0)
    succeeded = Column(Integer, nullable=False, default=0)
    failed = Column(Integer, nullable=False, default=0)
    prompt_tokens = Column(Integer, nullable=False, default=0)
    completion_tokens = Column(Integer, nullable=False, default=0)


class AIModelCache(Base):
    __tablename__ = "ai_model_cache"
    cache_key = Column(String(64), primary_key=True)
    user_id = Column(ForeignKey("users.id"), nullable=False, index=True)
    models_json = Column(Text, nullable=False, default="[]")
    details_json = Column(Text, nullable=False, default="[]", server_default="[]")
    fetched_at = Column(DateTime, nullable=False, default=now)


class AIPlatformConnection(Base):
    __tablename__ = "ai_platform_connections"

    id = Column(String(36), primary_key=True)
    name = Column(String(100), nullable=False)
    protocol = Column(String(24), nullable=False)
    base_url = Column(String(350), nullable=False)
    key_cipher = Column(Text, nullable=False)
    deleted_at = Column(DateTime)
    traffic_policy = Column(JSON, nullable=False, default=dict, server_default="{}")
    traffic_state = Column(JSON, nullable=False, default=dict, server_default="{}")
    enabled = Column(Boolean, nullable=False)
    revision = Column(Integer, nullable=False, default=1)
    request_profile = Column(
        String(40), nullable=False, default="standard", server_default="standard"
    )


class AIPlatformModel(Base):
    __tablename__ = "ai_platform_models"
    __table_args__ = (UniqueConstraint("connection_id", "provider_model_id"),)

    id = Column(String(36), primary_key=True)
    connection_id = Column(ForeignKey("ai_platform_connections.id"), nullable=False)
    provider_model_id = Column(String(200), nullable=False)
    name = Column(String(100), nullable=False)
    capabilities = Column(JSON, nullable=False, default=list)
    reported_capabilities = Column(JSON, nullable=False, default=list, server_default="[]")
    verified_capabilities = Column(JSON, nullable=False, default=list)
    status = Column(String(16), nullable=False, default="draft")
    access = Column(String(16), nullable=False, default="restricted")
    supplier_rates = Column(JSON, nullable=True)
    supplier_pricing_draft = Column(JSON(none_as_null=True), nullable=True)
    user_credit_pricing = Column(JSON(none_as_null=True), nullable=True)
    probe_max_cost_minor = Column(BigInteger)
    revision = Column(Integer, nullable=False, default=1)


class AIPlatformModelGrant(Base):
    __tablename__ = "ai_platform_model_grants"

    model_id = Column(ForeignKey("ai_platform_models.id"), primary_key=True)
    user_id = Column(ForeignKey("users.id"), primary_key=True, index=True)


class AIPlatformRouting(Base):
    __tablename__ = "ai_platform_routing"

    id = Column(Integer, primary_key=True)
    default_model_id = Column(ForeignKey("ai_platform_models.id"))
    fallback_model_id = Column(ForeignKey("ai_platform_models.id"))


class AIPlatformAudit(Base):
    __tablename__ = "ai_platform_audit"

    id = Column(Integer, primary_key=True)
    actor_id = Column(Integer, nullable=False)
    action = Column(String(32), nullable=False)
    resource_id = Column(String(36), nullable=False)
    changes = Column(JSON, nullable=False)
    created_at = Column(DateTime, default=now, nullable=False)


class AIPlatformAttempt(Base):
    __tablename__ = "ai_platform_attempts"
    __table_args__ = (
        Index("ix_ai_platform_attempts_created_at", "created_at"),
        Index("ix_ai_platform_attempts_provider_request", "connection_id", "provider_request_id"),
    )

    id = Column(Integer, primary_key=True)
    connection_id = Column(ForeignKey("ai_platform_connections.id"), nullable=False)
    model_id = Column(ForeignKey("ai_platform_models.id"), index=True)
    actor_id = Column(Integer, nullable=False)
    capability = Column(String(16), nullable=False)
    status = Column(String(16), nullable=False, default="dispatching")
    usage_quality = Column(String(12), nullable=False, default="unknown")
    input_tokens = Column(Integer)
    output_tokens = Column(Integer)
    usage_details = Column(JSON, nullable=False, default=dict, server_default="{}")
    served_model = Column(String(200))
    provider_request_id = Column(String(128))
    latency_ms = Column(Integer)
    cost_minor = Column(BigInteger)
    currency = Column(String(3))
    estimated_cost_minor = Column(BigInteger)
    supplier_rates = Column(JSON)
    reserved_cost_minor = Column(BigInteger, nullable=False)
    reserved_currency = Column(String(3), nullable=False)
    error = Column(String(32))
    created_at = Column(DateTime, default=now, nullable=False)


class AIPlatformStatementEntry(Base):
    __tablename__ = "ai_platform_statement_entries"
    __table_args__ = (
        UniqueConstraint("connection_id", "statement_ref", "line_ref"),
        UniqueConstraint("free_run_id", name="uq_ai_statement_free_run"),
        UniqueConstraint("wallet_run_id", name="uq_ai_statement_wallet_run"),
        CheckConstraint(
            "wallet_run_id IS NULL OR (attempt_id IS NULL AND free_run_id IS NULL)",
            name="ck_ai_statement_wallet_target",
        ),
        CheckConstraint(
            "attempt_id IS NULL OR free_run_id IS NULL", name="ck_ai_statement_single_target"
        ),
    )

    id = Column(Integer, primary_key=True)
    connection_id = Column(ForeignKey("ai_platform_connections.id"), nullable=False)
    attempt_id = Column(ForeignKey("ai_platform_attempts.id"), unique=True)
    free_run_id = Column(ForeignKey("ai_free_reservations.run_id", name="fk_ai_statement_free_run"))
    wallet_run_id = Column(ForeignKey("ai_wallet_runs.id", name="fk_ai_statement_wallet_run"))
    statement_ref = Column(String(128), nullable=False)
    line_ref = Column(String(128), nullable=False)
    provider_request_id = Column(String(128), nullable=False)
    currency = Column(String(3), nullable=False)
    amount_minor = Column(BigInteger, nullable=False)
    status = Column(String(24), nullable=False)
    actor_id = Column(Integer, nullable=False)
    created_at = Column(DateTime, default=now, nullable=False)


class AIWalletBucket(Base):
    __tablename__ = "ai_wallet_buckets"
    __table_args__ = (
        UniqueConstraint("user_id", "grant_key"),
        CheckConstraint("available >= 0 AND reserved >= 0", name="ck_ai_wallet_bucket_nonnegative"),
        CheckConstraint("scope IN ('general', 'local_only')", name="ck_ai_wallet_bucket_scope"),
        CheckConstraint(
            "expires_at IS NOT NULL OR (scope = 'general' AND "
            "(grant_key LIKE 'commerce:%' OR grant_key LIKE 'manual:%'))",
            name="ck_ai_wallet_bucket_expiry",
        ),
    )

    id = Column(Integer, primary_key=True)
    user_id = Column(ForeignKey("users.id"), nullable=False, index=True)
    grant_key = Column(String(80), nullable=False)
    scope = Column(String(16), nullable=False, default="general", server_default="general")
    available = Column(BigInteger, nullable=False)
    reserved = Column(BigInteger, nullable=False, default=0)
    expires_at = Column(DateTime, nullable=True)

    @hybrid_method
    def valid_at(self, at):
        return self.expires_at is None or self.expires_at > at

    @valid_at.expression
    def valid_at(cls, at):
        return cls.expires_at.is_(None) | (cls.expires_at > at)


class AIWalletRun(Base):
    __tablename__ = "ai_wallet_runs"
    __table_args__ = (
        UniqueConstraint("user_id", "request_key"),
        Index("ix_ai_wallet_runs_state_expiry", "state", "expires_at"),
        CheckConstraint("debited >= 0 AND debited <= quoted_max", name="ck_ai_wallet_run_quote"),
    )

    id = Column(String(36), primary_key=True)
    user_id = Column(ForeignKey("users.id"), nullable=False)
    model_id = Column(ForeignKey("ai_platform_models.id"), nullable=False)
    message_id = Column(ForeignKey("ai_messages.id", ondelete="SET NULL"), unique=True)
    request_key = Column(String(80), nullable=False)
    request_hash = Column(String(64), nullable=False)
    policy = Column(JSON, nullable=False)
    allocation = Column(JSON, nullable=False)
    quoted_max = Column(BigInteger, nullable=False)
    debited = Column(BigInteger, nullable=False, default=0)
    state = Column(String(16), nullable=False, default="reserved")
    reason = Column(String(32))
    expires_at = Column(DateTime, nullable=False)
    input_tokens = Column(Integer)
    output_tokens = Column(Integer)
    served_model = Column(String(200))
    created_at = Column(DateTime, nullable=False, default=now)
    provider_request_id = Column(String(128), index=True)
    dispatched_at = Column(DateTime)
    finished_at = Column(DateTime)


class AIFreeReservation(Base):
    __tablename__ = "ai_free_reservations"
    __table_args__ = (
        Index("ix_ai_free_reservations_day_user", "day", "user_id"),
        Index("ix_ai_free_reservations_day_connection", "day", "connection_id"),
        Index("ix_ai_free_reservations_day_model", "day", "model_id"),
        Index("ix_ai_free_reservations_provider_request", "connection_id", "provider_request_id"),
    )

    run_id = Column(ForeignKey("ai_wallet_runs.id"), primary_key=True)
    day = Column(String(10), nullable=False)
    user_id = Column(ForeignKey("users.id"), nullable=False)
    connection_id = Column(ForeignKey("ai_platform_connections.id"), nullable=False)
    model_id = Column(ForeignKey("ai_platform_models.id"), nullable=False)
    currency = Column(String(3), nullable=False)
    token_ceiling = Column(Integer, nullable=False)
    cost_ceiling_minor = Column(BigInteger, nullable=False)
    provider_request_id = Column(String(128))
    actual_tokens = Column(Integer)
    state = Column(String(24), nullable=False)


class AIWalletQuote(Base):
    __tablename__ = "ai_wallet_quotes"

    id = Column(String(36), primary_key=True)
    user_id = Column(ForeignKey("users.id"), nullable=False)
    model_id = Column(ForeignKey("ai_platform_models.id"), nullable=False)
    run_id = Column(ForeignKey("ai_wallet_runs.id"), unique=True)
    request_hash = Column(String(64), nullable=False)
    context_hash = Column(String(64), nullable=False)
    policy = Column(JSON, nullable=False)
    units = Column(BigInteger, nullable=False)
    expires_at = Column(DateTime, nullable=False, index=True)


class AIWalletEvent(Base):
    __tablename__ = "ai_wallet_events"
    __table_args__ = (UniqueConstraint("run_id", "bucket_id", "kind"),)

    id = Column(Integer, primary_key=True)
    bucket_id = Column(ForeignKey("ai_wallet_buckets.id"), nullable=False, index=True)
    run_id = Column(ForeignKey("ai_wallet_runs.id"))
    actor_id = Column(ForeignKey("users.id"), nullable=False)
    kind = Column(String(12), nullable=False)
    available_delta = Column(BigInteger, nullable=False)
    reserved_delta = Column(BigInteger, nullable=False)
    created_at = Column(DateTime, nullable=False, default=now)
