"""服务端 AI 供应商注册表及旧版设置的能力默认值。"""

from ..errors import ApiError

DEFAULT_PROVIDER_ID = "deepseek"

PROVIDERS = {
    "deepseek": {
        "label": "DeepSeek",
        "base_url": "https://api.deepseek.com/v1",
        "default_model": "deepseek-chat",
        "protocol": "openai",
        "supports_tools": True,
        "supports_images": False,
    },
    "moonshot": {
        "label": "Kimi",
        "base_url": "https://api.moonshot.cn/v1",
        "default_model": "moonshot-v1-8k",
        "protocol": "openai",
        "supports_tools": True,
        "supports_images": False,
    },
    "zhipu": {
        "label": "智谱 GLM",
        "base_url": "https://open.bigmodel.cn/api/paas/v4",
        "default_model": "glm-4-flash",
        "protocol": "openai",
        "supports_tools": True,
        "supports_images": True,
    },
    "siliconflow": {
        "label": "硅基流动",
        "base_url": "https://api.siliconflow.cn/v1",
        "default_model": "Qwen/Qwen2.5-7B-Instruct",
        "protocol": "openai",
        "supports_tools": True,
        "supports_images": False,
    },
    "openai": {
        "label": "OpenAI",
        "base_url": "https://api.openai.com/v1",
        "default_model": "gpt-4o-mini",
        "protocol": "openai",
        "supports_tools": True,
        "supports_images": True,
    },
    "claude": {
        "note": "仅对话可用，暂不支持工具调用",
        "label": "Claude",
        "base_url": "https://api.anthropic.com",
        "default_model": "claude-sonnet-4-5",
        "protocol": "anthropic",
        "supports_tools": False,
        "supports_images": True,
    },
    "gemini": {
        "label": "Gemini",
        "base_url": "https://generativelanguage.googleapis.com/v1beta/openai",
        "default_model": "gemini-2.5-flash",
        "protocol": "openai",
        "supports_tools": True,
        "supports_images": True,
    },
    "qwen": {
        "label": "通义千问 Qwen",
        "base_url": "https://dashscope.aliyuncs.com/compatible-mode/v1",
        "default_model": "qwen-plus",
        "protocol": "openai",
        "supports_tools": True,
        "supports_images": True,
    },
    "doubao": {
        "note": "模型为火山方舟 Endpoint ID，请展开下方修改模型",
        "label": "豆包（火山方舟）",
        "base_url": "https://ark.cn-beijing.volces.com/api/v3",
        "default_model": "",
        "protocol": "openai",
        "supports_tools": True,
        "supports_images": True,
    },
    # --- 2026-12-01 扩展：以下条目均以官方文档核实为准（见回报） ---
    # 文心一言（百度千帆）：OpenAI 兼容 v2 端点 + Bearer API Key（bce-v3/ALTAK-…）。
    # 旧版 v1 OAuth access_token 已被官方废弃，不再支持。默认模型 ernie-5.1 为
    # 当前旗舰（文本输入/输出，支持工具调用，不支持图片输入）。
    "qianfan": {
        "note": "用新版 API Key（bce-v3/ALTAK-…），旧版 v1 OAuth 已废弃",
        "label": "文心一言（千帆）",
        "base_url": "https://qianfan.baidubce.com/v2",
        "default_model": "ernie-5.1",
        "protocol": "openai",
        "supports_tools": True,
        "supports_images": False,
    },
    # 讯飞星火（星辰 MaaS）：新一代接入走 MaaS  host + Bearer MaaS API Key，
    # 模型 spark-x2.6（293B MoE 旗舰）。旧端点 spark-api-open.xf-yun.com/v1 只
    # 对应 4.0Ultra 等老模型，不再作为默认。
    "spark": {
        "note": "用星辰 MaaS API Key",
        "label": "讯飞星火（星辰 MaaS）",
        "base_url": "https://maas-api.cn-huabei-1.xf-yun.com/v2",
        "default_model": "spark-x2.6",
        "protocol": "openai",
        "supports_tools": True,
        "supports_images": False,
    },
    # 百川智能：OpenAI 兼容，Bearer 鉴权；Baichuan4-Turbo 为官方示例默认模型，
    # 支持 Function Calling（OpenAI tools 格式）。
    "baichuan": {
        "label": "百川智能",
        "base_url": "https://api.baichuan-ai.com/v1",
        "default_model": "Baichuan4-Turbo",
        "protocol": "openai",
        "supports_tools": True,
        "supports_images": False,
    },
    # MiniMax：大陆账号默认 api.minimaxi.com/v1（国际账号为 api.minimax.io/v1，
    # 用户可在 AI 设置里手动改 base_url）。默认模型 MiniMax-M3.1-Flash 为官方
    # 文档当前推荐的 OpenAI 兼容模型 ID；M2 系列已于 2026-11 退役。
    "minimax": {
        "note": "大陆账号默认地址；国际账号用 api.minimax.io/v1，可展开修改",
        "label": "MiniMax",
        "base_url": "https://api.minimaxi.com/v1",
        "platform_alternatives": ("https://api.minimax.io/v1",),
        "default_model": "MiniMax-M3.1-Flash",
        "protocol": "openai",
        "supports_tools": True,
        "supports_images": True,
    },
    # 阶跃星辰：OpenAI 兼容，Bearer API Key；step-5-preview 为官方推荐旗舰
    # （1M 上下文，文本/图片/视频输入，面向多步骤 Agent 任务）。
    "stepfun": {
        "label": "阶跃星辰",
        "base_url": "https://api.stepfun.com/v1",
        "default_model": "step-5-preview",
        "protocol": "openai",
        "supports_tools": True,
        "supports_images": True,
    },
    # 腾讯混元：OpenAI 兼容，Bearer TokenHub API Key（不是 CAM SecretId/SK）。
    # hunyuan-turbos-latest 为腾讯云官方文档示例模型；混元正迁移至 TokenHub，
    # 新旗舰 Hy4（模型 ID hy4）用户可在模型栏手动填写。
    "hunyuan": {
        "note": "用 TokenHub API Key，不是 CAM SecretId/SK",
        "label": "腾讯混元",
        "base_url": "https://api.hunyuan.cloud.tencent.com/v1",
        "default_model": "hunyuan-turbos-latest",
        "protocol": "openai",
        "supports_tools": True,
        "supports_images": False,
    },
    # 零一万物 Yi：OpenAI 兼容，Bearer API Key；yi-lightning 为高性价比旗舰，
    # 支持 Function Calling。注：官方文档页未直接拉取，base_url 与模型 ID 由
    # 两家独立来源一致证实（见回报），使用中如遇 404 请先核对模型名。
    "yi": {
        "note": "官方文档页未直接拉取到，模型名如遇 404 请先核对",
        "label": "零一万物 Yi",
        "base_url": "https://api.lingyiwanwu.com/v1",
        "default_model": "yi-lightning",
        "protocol": "openai",
        "supports_tools": True,
        "supports_images": False,
    },
    "custom": {
        "note": "默认放开工具与图片能力；请填写 OpenAI 兼容的服务地址与模型，如 OneAPI、Ollama、vLLM",
        "label": "自定义",
        "base_url": "",
        "default_model": "",
        "protocol": "openai",
        # 自定义端点不预判模型能力，默认放开；实际是否支持由上游模型决定，
        # 用户可在设置页手动关闭不支持的图片/工具能力。
        "supports_tools": True,
        "supports_images": True,
    },
}


def platform_endpoint(provider_id: str, endpoint: str = "") -> str:
    """Select an exact reviewed HTTPS API base for a platform credential."""
    provider = PROVIDERS.get(provider_id)
    if not provider or not provider["base_url"]:
        raise ApiError(400, 40001, "平台连接仅支持已登记的服务商")
    default = provider["base_url"]
    candidate = endpoint.strip().rstrip("/") or default
    if candidate not in (default, *provider.get("platform_alternatives", ())):
        raise ApiError(400, 40001, "平台连接地址未登记")
    return candidate


def public_catalog() -> dict:
    """返回浏览器配置所需的元数据。能力字段仅表示旧版设置默认值。"""
    return {
        "default_provider": DEFAULT_PROVIDER_ID,
        "providers": [
            {
                "id": provider_id,
                "label": provider["label"],
                "base_url": provider["base_url"],
                "default_model": provider["default_model"],
                "supports_images": provider["supports_images"],
                "supports_tools": provider["supports_tools"],
                "note": provider.get("note", ""),
            }
            for provider_id, provider in PROVIDERS.items()
        ],
    }
