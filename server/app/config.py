from pathlib import Path
from typing import Literal
from pydantic import BaseModel, ConfigDict, Field
from pydantic_settings import BaseSettings, SettingsConfigDict

BASE_DIR = Path(__file__).resolve().parents[1]


class AIOwnerProbeQuote(BaseModel):
    model_config = ConfigDict(extra="forbid")

    connection_id: str = Field(min_length=1, max_length=36)
    model: str = Field(min_length=1, max_length=200)
    version: str = Field(max_length=128)
    capability: str = Field(min_length=1, max_length=32)
    max_cost_micros: int = Field(strict=True, ge=1, le=100_000_000)


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env", extra="ignore", hide_input_in_errors=True
    )

    environment: str = "development"  # development | test | production
    database_url: str = "sqlite:///" + (BASE_DIR / "data" / "dev.sqlite").as_posix()

    # JWT
    jwt_secret: str = ""
    jwt_issuer: str = "yanshi"
    jwt_audience: str = "yanshi-web"
    access_seconds: int = Field(default=7200, ge=60, le=86400)  # 2 小时
    refresh_seconds: int = Field(default=1209600, ge=3600, le=2592000)  # 14 天

    # 跨域
    public_origin: str = "http://localhost:27341"
    cors_origins: str = "http://localhost:27341,http://127.0.0.1:27341,http://localhost:5173,http://127.0.0.1:5173"

    # 内测统一账号密码；关闭此部署开关后才允许配置其他登录方式。
    auth_password_only: bool = True
    # email 表示邮箱账号，验证码登录另受 auth_password_only 控制。
    auth_channels: str = "email"  # 逗号分隔：email,wechat,qq,phone
    # 邮箱验证码/注册仅允许的邮箱域名（逗号分隔；留空=不限制，公开注册用空值）
    auth_email_domains: str = ""
    auth_qq_numeric_only: bool = False
    github_client_id: str = ""
    github_client_secret: str = ""
    wechat_app_id: str = ""
    wechat_app_secret: str = ""
    qq_app_id: str = ""
    qq_app_secret: str = ""
    account_max_users: int = Field(default=100, ge=0, le=1000000)
    registration_open: bool = False
    features: str = "text_room,resource,post,inspiration,dream_school"
    sms_secret_id: str = ""
    sms_secret_key: str = ""
    sms_sdk_app_id: str = ""
    sms_sign_name: str = ""
    sms_template_id: str = ""
    sms_region: str = "ap-guangzhou"
    sms_provider: str = ""  # 留空 = 未接入短信服务

    room_sfu_enabled: bool = False
    room_sfu_url: str = ""
    room_ice_servers: str = '[{"urls":"stun:stun.l.google.com:19302"}]'
    room_turn_urls: str = ""
    room_turn_secret: str = ""
    room_turn_ttl: int = Field(default=43200, ge=600, le=86400)

    # 邮件（QQ SMTP 465 SSL；留空且 mail_console=true 时验证码打印到控制台）
    mail_console: bool = True
    smtp_host: str = ""
    smtp_port: int = Field(default=465, ge=1, le=65535)
    smtp_user: str = ""
    smtp_password: str = ""
    smtp_from: str = ""
    mail_directory: Path = BASE_DIR / "data" / "mail"

    # seed 初始管理员
    admin_email: str = "2667598938@qq.com"
    admin_password: str = ""

    # 图片存储：本地开发用 data/uploads；生产切七牛 Kodo（私有 bucket + S3 签名 URL）
    image_storage: Literal['local', 'qiniu'] = "local"
    image_directory: Path = BASE_DIR / "data" / "uploads"
    image_max_avatar_bytes: int = 2 * 1024 * 1024
    image_max_bytes: int = 5 * 1024 * 1024
    storage_min_free_bytes: int = Field(default=512 * 1024 * 1024, ge=0)
    storage_quota_bytes: int = (
        200 * 1024 * 1024
    )  # 每用户 200MiB；站点总对象存储容量需另行规划
    qiniu_access_key: str = ""
    qiniu_secret_key: str = ""
    qiniu_bucket: str = "sharearea"
    qiniu_s3_region: str = "cn-south-1"
    qiniu_domain: str = ""  # img.duzhi.xin（备案 + CNAME 后填）

    # 旧平台配置仅兼容读取，AI接口不会使用；实际调用严格要求本人BYOK。
    volc_api_key: str = ""
    volc_model: str = "doubao-seed-2-1-pro-260915"
    volc_base_url: str = "https://ark.cn-beijing.volces.com/api/v3"
    ai_max_tokens: int = 4096
    ai_daily_limit: int = Field(default=100, ge=1, le=10000)
    # P5：AI 按量计费。审批授权用户每天 ai_daily_limit 次；无授权的免费用户
    # 每天 ai_free_daily_limit 次（默认 5 次）；VIP 包月用户在有效期内不限量
    #（ai_vip_daily_limit=0 表示不限量，>0 则为 VIP 每日上限）。
    ai_free_daily_limit: int = Field(default=5, ge=0, le=10000)
    ai_vip_daily_limit: int = Field(default=0, ge=0, le=10000)
    # P5：VIP 定价默认值（元）。“默认定价，用户可改”，见 services/billing.py。
    vip_price_monthly: int = Field(default=19, ge=0)
    vip_price_quarterly: int = Field(default=49, ge=0)
    vip_price_yearly: int = Field(default=149, ge=0)
    # 兼容旧部署；生产出口已改为允许任意公网 HTTPS，本字段不再参与域名限制。
    ai_custom_hosts: str = ""
    ai_allow_private_hosts: bool = False
    ai_vision_enabled: bool = True
    ai_context_budget: int = 6000
    ai_tools_enabled: bool = True
    ai_server_vision: bool = False
    ai_server_tools: bool = False
    brave_search_api_key: str = ""
    # 凭据加密密钥独立于 JWT；历史版本仅用于解密，环境变量接受 JSON 对象。
    ai_key_enc_secret: str = Field(default="", repr=False, exclude=True)
    ai_key_enc_version: str = "1"
    ai_key_enc_previous: dict[str, str] = Field(default_factory=dict, repr=False, exclude=True)
    # 可为平台配置独立主密钥，避免新开平台连接时改动旧 BYOK 与临时状态的密钥配置。
    ai_platform_key_enc_secret: str = Field(default="", repr=False, exclude=True)
    ai_platform_key_enc_version: str = "1"
    ai_platform_key_enc_previous: dict[str, str] = Field(default_factory=dict, repr=False, exclude=True)
    ai_owner_totp_secret: str = Field(default="", repr=False, exclude=True)
    ai_owner_probe_daily_budget_micros: int = Field(default=0, ge=0, le=1_000_000_000)
    ai_owner_probe_daily_attempts: int = Field(default=0, ge=0, le=100)
    ai_owner_probe_currency: Literal["CNY", "USD"] = "CNY"
    ai_owner_probe_quotes: list[AIOwnerProbeQuote] = Field(default_factory=list, max_length=1000)

    @property
    def enabled_features(self):
        return [x.strip() for x in self.features.split(",") if x.strip()]

    @property
    def ai_enabled(self):
        return bool(self.volc_api_key)

    @property
    def sms_usable(self) -> bool:
        """短信验证码能否实际发出：判定与 services.sms.send_sms 完全一致。
        腾讯云须六项齐全；未接提供商时仅非生产环境有控制台兜底，
        生产环境无提供商发不出码。"""
        if self.sms_provider == 'tencent':
            return bool(self.sms_secret_id and self.sms_secret_key and self.sms_sdk_app_id
                        and self.sms_sign_name and self.sms_template_id)
        if self.sms_provider in ('', 'console'):
            return self.environment != 'production'
        return False

    @property
    def enabled_auth_channels(self) -> list:
        """只列出能真正完成一次登录的渠道：列了却没配凭证的渠道不出现，
        前端就不会展示点开即 403 的按钮。OAuth 回调要 id+secret 两件，
        只配 id 的不算可用；手机号按 sms_usable（与 send_sms 同判定）；
        email 与未知渠道保持原有行为。"""
        if self.auth_password_only:
            return ["email"]
        gates = {
            'github': bool(self.github_client_id and self.github_client_secret),
            'wechat': bool(self.wechat_app_id and self.wechat_app_secret),
            'qq': bool(self.qq_app_id and self.qq_app_secret),
            'phone': self.sms_usable,
        }
        return [x.strip() for x in self.auth_channels.split(",")
                if x.strip() and gates.get(x.strip(), True)]

    @property
    def cors_list(self):
        return [o.strip() for o in self.cors_origins.split(",") if o.strip()]

    @property
    def is_sqlite(self):
        return self.database_url.startswith("sqlite")
