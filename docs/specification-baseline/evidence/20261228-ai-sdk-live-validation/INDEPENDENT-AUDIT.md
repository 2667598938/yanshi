# AI-GW-13 真实供应商联调独立审计

- 固定代码候选：`c8df9215cb5452c1c0056f9a47a7e66590ca42eb`；与结果 metadata 及审查时 HEAD 一致。
- 审计输入：`/workspace/scratch/ai-gateway-live.py`、`/workspace/scratch/ai-gateway-live-results.json`、候选 Provider/LiteLLM/SSE 源码及现行授权台账。
- 审计者只读检查上述材料，并用本地 Python 重新计算统计、Token 数值约束及已通过行的模型标识匹配。不读取进程内存/凭据，不重发真实请求，不修改仓库文件。
- 结论：记录支持 **3 次目录读取通过，24 次生成尝试中 18 通过、6 失败**。失败全部保留。该结果证明本次选定 Provider 层检查，不证明目录中的其他模型、正式费用、平台 HTTP 全链路或生产就绪。

## 授权与真实执行边界

现行 `AUTH-AI-PROVIDER-TEST-20261228` 已记录 Owner 后续允许 678 必要模型联调，取代早先禁止新增付费测试的限制；天翼可必要授权联调；腾讯仍先核实免费权限。结果中腾讯仅 1 次目录读取、没有生成行，harness 对 tencent 的非 catalog 作业也保留 not_run 硬拦截。目录读取无法证明免费资格，三行均明确标注 `not_established_by_catalog`。

隐藏 stdin 回显、进程 82540 退出 0 及结束打印 CREDENTIALS_DISCARDED 由实施者的现场执行记录提供；本审计没有接触输入凭据或检查进程内存。源码只从 stdin 读凭据，没有文件/命令行凭据常量；结束 clear 容器不等同于内存安全擦除，本审计不作这种额外声明。

## 实际出口、转换与解析

脚本直接构造未改动的 `Provider`，没有替换 DNS、TLS、HTTP 客户端、请求转换或响应解析。正常请求依次经 base URL 校验、公网地址解析、固定已校验数字 IP 连接（若有配置则数字 IP CONNECT 代理）和系统 TLS 证书/主机名校验。LiteLLM adapters 被设为 offline/local-cost-map，实际仅作请求转换；HTTP 和普通/SSE 响应解析由研时原生实现完成。`require_model_match=True` 保留明确不同模型时的拒绝。审计核对的是源码及调用路径，没有独立抓包或服务器端请求原件，不能只凭 metadata 字符串扩大为网络层专项认证。

这套 harness 直接调用 Provider，未经过管理员或普通用户 HTTP 路由，未联动验证认证/授权中间件、探测预算、渠道限流、钱包预占、计费幂等、结算和账单录入；这些保持既有本地测试证据，不能转称此次真实全链路通过。

## 结果与判定核对

目录条目数为天翼 5、678 为 44、腾讯为 174，均与实际模型数组长度一致。生成按供应商计数：天翼 16 次（11 通过、5 失败），678 为 8 次（7 通过、1 失败），腾讯 0 次。

18 个通过行的输入/输出 Token 均为正整数，输出不超过各实际上限；served_model 均存在，并通过候选 `_model_matches` 复核，其中 `deepseek-v4.1-flash:1214` 属于当前允许的快照标识匹配，不能表述为供应商内部模型权重的独立鉴定。原始答复正文未持久化，审计可检查 harness 的内容判定与最终结果字段，无法从摘要重新逐字验证原始答复；本报告据此限定证据范围。

- 文本和 SSE 的成功依赖原生 Provider 对固定 OK、结束状态及用量的判定。
- 工具仅核验固定 `record_probe` 工具名与 `{result: verified}` 合成参数，没有执行普通用户工具。
- 视觉仅核验本地生成的 32×32 红图，不代表任意图片或用户图片工作流。
- 长上下文仅核验 4 消息、25,558 内容字节中的固定标记回忆，不代表模型最大上下文。两个成功行的输入分别为 6,751 和 6,752 Token，输出为 7 和 84，未截断。harness 的 context 谓词本身没有要求 inputs>0，但本次实际结果均>0，此次不因此误报。

失败明细及状态保留如下：

1. 天翼 OpenAI 视觉、Anthropic 长上下文、Anthropic 工具最初各 1 次 `dns_failed`。静态请求路径支持其在连接/DNS阶段失败；原失败没有 Token、请求 ID 或费用证据，不能据此伪造供应商实扣为零。后续对应 3 次独立检查成功，原失败仍占 24 次尝试中的 3 次。harness 无自动生成重试逻辑；本审计只读结果，DNS 恢复现场过程由实施者记录。
2. 天翼 OpenAI 推理返回 truncated，报告输出 258 Token，高于设置的 256，正确保留 failed/usage_confirmed=false；不能声称该模型在当前上限推理通过。
3. 天翼 Anthropic 视觉返回 `upstream_http_error`，失败保留。未保留确切 HTTP 状态及响应原文，不能进一步指定供应商错误原因。
4. 678 长上下文返回 `upstream_model_mismatch`，正确保持 failed。该 harness 的异常分支没有落下返回模型字段，也没有回填本地 callback 收到的引用摘要；这两项保持 unknown，不能反推实际返回模型或补造账单凭据。

## 每次生成记录

| 次序 | 供应商 | 协议 | 检查 | 请求模型 | 结果 | 输入Token | 输出Token | 原始记录原因/状态 |
|---|---|---|---|---|---|---:|---:|---|
| 1 | tianyi | openai_compatible | text | xing4.1-preview | passed | 9 | 1 | succeeded |
| 2 | tianyi | openai_compatible | stream_text | xing4.1-preview | passed | 9 | 1 | succeeded |
| 3 | tianyi | openai_compatible | context | xing4.1-preview | passed | 6751 | 7 | marker_verified |
| 4 | tianyi | openai_compatible | tools | xing4.1-preview | passed | 182 | 7 | succeeded |
| 5 | tianyi | openai_compatible | vision | xing-vl2.0 | failed | unknown | unknown | dns_failed |
| 6 | tianyi | openai_compatible | reasoning | xing4.1-preview | failed | 30 | 258 | truncated |
| 7 | tianyi | anthropic | text | xing4.1-preview | passed | 10 | 35 | succeeded |
| 8 | tianyi | anthropic | stream_text | xing4.1-preview | passed | 10 | 43 | succeeded |
| 9 | tianyi | anthropic | context | xing4.1-preview | failed | unknown | unknown | dns_failed |
| 10 | tianyi | anthropic | tools | xing4.1-preview | failed | unknown | unknown | dns_failed |
| 11 | tianyi | anthropic | vision | xing-vl2.0 | failed | unknown | unknown | upstream_http_error |
| 12 | tianyi | anthropic | text | xing4.0-29b-a4b | passed | 11 | 30 | succeeded |
| 13 | tianyi | anthropic | stream_text | xing4.0-29b-a4b | passed | 11 | 125 | succeeded |
| 14 | 678 | openai_compatible | text | deepseek-v4.1-flash | passed | 150 | 3 | succeeded |
| 15 | 678 | openai_compatible | stream_text | deepseek-v4.1-flash | passed | 150 | 3 | succeeded |
| 16 | 678 | openai_compatible | context | deepseek-v4.1-flash | failed | unknown | unknown | upstream_model_mismatch |
| 17 | 678 | openai_compatible | text | gpt-6.2-sol | passed | 162 | 5 | succeeded |
| 18 | 678 | openai_compatible | tools | gpt-6.2-sol | passed | 207 | 18 | succeeded |
| 19 | 678 | openai_compatible | vision | gemini-4-carbon | passed | 85 | 2 | succeeded |
| 20 | 678 | anthropic | text | claude-sonnet-5-6 | passed | 254 | 18 | succeeded |
| 21 | 678 | anthropic | stream_text | claude-sonnet-5-6 | passed | 254 | 4 | succeeded |
| 22 | tianyi | openai_compatible | vision | xing-vl2.0 | passed | 79 | 2 | succeeded |
| 23 | tianyi | anthropic | context | xing4.1-preview | passed | 6752 | 84 | marker_verified |
| 24 | tianyi | anthropic | tools | xing4.1-preview | passed | 182 | 70 | succeeded |

## 去敏与费用

脚本不写凭据/base URL、原始正文、原始 HTTP 错误或完整请求 ID；请求 ID 仅存 SHA-256，缺少时为 null。`usage_details` 来自 Provider 的白名单整数计数，非供应商账单或套餐数据。异常一般只落固定 Provider 码或异常类名，结果文件未出现 credential_in_output_blocked 或附带秘密字段。审计者未获得密钥，因此不声称已用密钥逐字扫描证明绝无密钥；判断基于源码的数据流和去敏结果结构。

所有实际供应商实扣均未知，metadata.actual_supplier_charges 为 null。Token 用量不能直接当作真实费用，也不代表免费资格。部分成功行没有请求 ID 摘要，账单关联能力不能据此次实测直接宣布完备。未进行生产故障切换、管理员/钱包 HTTP 全链路、生产网络/负载验收、合并或生产部署。

## 固定输入 SHA-256

- `/workspace/scratch/ai-gateway-live-results.json`: `60a2a82febe97f8cc1b014e890c577796d3806fc266eaa6f5554ec015ed5a991`
- `/workspace/scratch/ai-gateway-live.py`: `4e5cf541afc55df4b35f45da465a0183a94f4ca0574f4374b95537863062872d`
- `/workspace/yanshi/server/app/services/ai_providers.py`: `cfe3c2e4cb054b10547bf4b35da678f25ba13d331b787bc1acdf7458b3648fd9`
- `/workspace/yanshi/server/app/services/ai_litellm.py`: `9948c84f5cee9278606aab12591490c0c2211b4bc664e52b37f0e916f0183659`
- `/workspace/yanshi/server/app/services/ai_provider_sse.py`: `6ede1f5042f0c7feac2cbd798ac76aebcc65a4bedb01e430d38f9dd9eee1711f`
