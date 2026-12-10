from pathlib import Path
from typing import Literal

from pydantic import Field, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

BASE_DIR = Path(__file__).resolve().parents[1]


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore", hide_input_in_errors=True)

    # Literal 校验：拼错（如 prodution）启动即报错，不再 fail-open 成非生产
    # （Cookie Secure、沙箱支付、短信控制台兜底等都以 production 为开关）。
    environment: Literal["development", "test", "production"] = "development"

    @field_validator("environment", mode="before")
    @classmethod
    def _normalize_environment(cls, value):
        # 兼容大小写/首尾空白的历史写法，归一化后再走 Literal 校验。
        return value.strip().lower() if isinstance(value, str) else value

    database_url: str = "sqlite:///" + (BASE_DIR / "data" / "dev.sqlite").as_posix()

    # JWT
    jwt_secret: str = ""
    jwt_issuer: str = "yanshi"
    jwt_audience: str = "yanshi-web"
    access_seconds: int = Field(default=7200, ge=60, le=86400)  # 2 小时
    # 勾选“保持登录”时 refresh Cookie 的滑动有效期；默认 30 天。
    refresh_seconds: int = Field(default=2592000, ge=3600, le=2592000)
    # 不勾选时使用浏览器会话 Cookie，刷新凭证最多保留 12 小时。
    session_refresh_seconds: int = Field(default=43200, ge=3600, le=604800)

    # 跨域
    public_origin: str = "http://localhost:27341"
    cors_origins: str = (
        "http://localhost:27341,http://127.0.0.1:27341,http://localhost:5173,http://127.0.0.1:5173"
    )

    # 应急总开关：true 时只保留账号密码登录，关闭邮箱验证码、注册和第三方入口。
    auth_password_only: bool = False
    # 对外只开放 email；wechat/qq/phone/github 的代码保留，配置凭证后再显式加入。
    auth_channels: str = "email"  # 逗号分隔：email,wechat,qq,phone,github
    # 邮箱验证码/注册仅允许的邮箱域名（逗号分隔；留空=不限制）
    auth_email_domains: str = "qq.com"
    # false 允许 QQ 邮箱别名（如 12345@qq.com 之外的 alias@qq.com）
    auth_qq_numeric_only: bool = False
    github_client_id: str = ""
    github_client_secret: str = ""
    wechat_app_id: str = ""
    wechat_app_secret: str = ""
    qq_app_id: str = ""
    qq_app_secret: str = ""
    account_max_users: int = Field(default=100, ge=0, le=1000000)
    registration_open: bool = True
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
    room_sfu_api_key: str = ""
    room_sfu_api_secret: str = ""
    room_sfu_token_ttl: int = 3600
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
    image_storage: Literal["local", "qiniu"] = "local"
    image_directory: Path = BASE_DIR / "data" / "uploads"
    image_max_avatar_bytes: int = 2 * 1024 * 1024
    image_max_bytes: int = 5 * 1024 * 1024
    storage_min_free_bytes: int = Field(default=512 * 1024 * 1024, ge=0)
    storage_quota_bytes: int = 200 * 1024 * 1024  # 每用户 200MiB；站点总对象存储容量需另行规划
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
    # （ai_vip_daily_limit=0 表示不限量，>0 则为 VIP 每日上限）。
    ai_free_daily_limit: int = Field(default=5, ge=0, le=10000)
    ai_vip_daily_limit: int = Field(default=0, ge=0, le=10000)
    # P5：VIP 定价默认值（元）。“默认定价，用户可改”，见 services/billing.py。
    vip_price_monthly: int = Field(default=19, ge=0)
    vip_price_quarterly: int = Field(default=49, ge=0)
    vip_price_yearly: int = Field(default=149, ge=0)
    # 商业化：disabled 关闭购买；sandbox 仅本地/测试可用；wechat/alipay 需真实商户凭证。
    commerce_payment_mode: Literal["disabled", "manual", "sandbox", "wechat", "alipay"] = "manual"
    commerce_sandbox_secret: str = ""
    # 在线支付总开关。默认关闭；即使配置了商户凭证，也只有该开关为 true 才会创建真实支付单。
    commerce_online_enabled: bool = False
    wechat_pay_mch_id: str = ""
    wechat_pay_app_id: str = ""
    wechat_pay_api_v3_key: str = ""
    wechat_pay_cert_serial: str = ""
    wechat_pay_private_key: str = ""
    wechat_pay_platform_public_key: str = ""
    wechat_pay_notify_url: str = ""
    alipay_app_id: str = ""
    alipay_private_key: str = ""
    alipay_public_key: str = ""
    alipay_notify_url: str = ""
    # 兼容旧部署；生产出口已改为允许任意公网 HTTPS，本字段不再参与域名限制。
    ai_custom_hosts: str = ""
    ai_allow_private_hosts: bool = False
    ai_vision_enabled: bool = True
    ai_context_budget: int = 6000
    support_auto_dispatch: bool = False
    support_first_response_minutes: int = 30
    support_resolution_minutes: int = 1440
    ai_tools_enabled: bool = True
    ai_server_vision: bool = False
    ai_server_tools: bool = False
    brave_search_api_key: str = ""
    # AI Key 加密主密钥。生产启动时必须独立配置。
    ai_key_enc_secret: str = ""
    ai_egress_proxy_url: str = ""  # Optional deployment-managed HTTP CONNECT proxy
    # 对话计量开关。开启后，后台已上架并授权的文本模型都可以由用户选择；未上架或未授权的模型不能使用。
    ai_isolated_wallet_enabled: bool = False
    # 可选。用户目录的默认模型；未配置或该模型不可用时，依次取后台设置的默认模型、目录中的第一个模型。
    ai_isolated_wallet_model_id: str = ""
    ai_isolated_free_enabled: bool = False
    ai_probe_daily_limit: int = Field(default=0, ge=0, le=1000)
    ai_probe_daily_budget_minor: int = Field(default=0, ge=0, le=1_000_000_000)
    ai_probe_currency: str = Field(default="", pattern=r"^([A-Z]{3})?$")
    ai_probe_max_concurrency: int = Field(default=1, ge=1, le=10)

    @property
    def ai_isolated_wallet_ready(self) -> bool:
        # 所有者确认正式环境同样开放对话：只看开关，不再限定环境或某一个指定的模型。
        return self.ai_isolated_wallet_enabled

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
        if self.sms_provider == "tencent":
            return bool(
                self.sms_secret_id
                and self.sms_secret_key
                and self.sms_sdk_app_id
                and self.sms_sign_name
                and self.sms_template_id
            )
        if self.sms_provider in ("", "console"):
            return self.environment != "production"
        return False

    @property
    def enabled_auth_channels(self) -> list:
        """只列出能真正完成一次登录的渠道：列了却没配凭证的渠道不出现，
        前端就不会展示点开即 403 的按钮。OAuth 回调要 id+secret 两件，
        只配 id 的不算可用；手机号按 sms_usable（与 send_sms 同判定）；
        email 保持原有行为；未知渠道名（拼写错误）直接过滤，不下发前端。"""
        if self.auth_password_only:
            return ["email"]
        gates = {
            "github": bool(self.github_client_id and self.github_client_secret),
            "wechat": bool(self.wechat_app_id and self.wechat_app_secret),
            "qq": bool(self.qq_app_id and self.qq_app_secret),
            "phone": self.sms_usable,
        }
        return [
            x.strip()
            for x in self.auth_channels.split(",")
            if x.strip() and (x.strip() == "email" or gates.get(x.strip(), False))
        ]

    @property
    def cors_list(self):
        return [o.strip() for o in self.cors_origins.split(",") if o.strip()]

    @property
    def is_sqlite(self):
        return self.database_url.startswith("sqlite")


def validate_production_invariants(settings: Settings) -> None:
    """生产不变量的应用层检查，create_app 启动时调用。

    部署脚本 deploy.sh 有更严的站点级预检，但手动 `docker compose up`
    绕过脚本时也必须拦住弱密钥/明文 origin/控制台验证码等危险配置。
    非生产环境直接放行，保持 dev/test 兼容。错误信息不含任何密钥值。
    密钥长度门槛与 deploy.sh 预检一致（>=48，文档推荐 openssl rand -hex 48）。
    """
    if settings.environment != "production":
        return
    problems = []
    if len(settings.jwt_secret.strip()) < 48 or "REPLACE_WITH" in settings.jwt_secret:
        problems.append("JWT_SECRET 至少 48 字符且不能是模板占位值")
    if len(settings.ai_key_enc_secret.strip()) < 48 or "REPLACE_WITH" in (
        settings.ai_key_enc_secret
    ):
        problems.append("AI_KEY_ENC_SECRET 至少 48 字符且不能是模板占位值")
    if settings.jwt_secret.strip() and settings.jwt_secret.strip() == (
        settings.ai_key_enc_secret.strip()
    ):
        problems.append("JWT_SECRET 与 AI_KEY_ENC_SECRET 必须相互独立")
    if settings.mail_console:
        problems.append("MAIL_CONSOLE 生产环境必须为 false（验证码不得打到控制台）")
    if not settings.public_origin.startswith("https://"):
        problems.append("PUBLIC_ORIGIN 生产环境必须为 https://（refresh Cookie 依赖 Secure）")
    if any(not origin.startswith("https://") for origin in settings.cors_list):
        problems.append("CORS_ORIGINS 生产环境只允许 https:// origin")
    if settings.commerce_payment_mode == "sandbox":
        problems.append("COMMERCE_PAYMENT_MODE 生产环境不能为 sandbox")
    if settings.ai_allow_private_hosts:
        problems.append("AI_ALLOW_PRIVATE_HOSTS 生产环境必须为 false")
    if settings.sms_provider == "console":
        problems.append("SMS_PROVIDER 生产环境不能为 console")
    if problems:
        raise RuntimeError("生产配置不变量检查失败：" + "；".join(problems))
