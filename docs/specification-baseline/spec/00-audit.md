# 00 旧项目审计与冲突处置

方法：解包检查树结构、当前规则、核心后端服务/模型/路由、前端导航和重点页面源代码。629 个 ZIP 条目，42 个 `web/src/views` 文件（含 auth 子目录），60 个 `server/app/tests` 文件（含 conftest），60 个模型 `__tablename__` 声明。旧进度文档记载的46表等数量仅对应当时版本；没有运行迁移去确认实际库表数。未启动应用、未执行 pytest/npm test、未连真实供应商、未检查全部页面的运行时截图；不能宣称所有漏洞均已复现。

## 矛盾与问题台账

| ID | 类型/优先级 | 旧文件证据（根目录相对路径） | 判定及影响 | 新规范 |
|---|---|---|---|---|
| A01 | 文档冲突/P0 | `docs/design-2026-10-25/PRD-当前规则.md` §1、§8；`server/app/services/ai_agent.py` `tool_definitions/execute_tool` | 旧规则排除通用 Function Call，后续实际允许读系统数据/搜索及创建草稿；不同阶段规则不能同时作为权威 | AI-01~09 |
| A02 | 产品冲突/P0 | `server/app/services/billing.py` `ai_effective_limit`；`server/app/config.py` 91–108；`web/src/views/VipView.vue` | 默认 VIP 不限次，免费每天5次；与已确认的固定 Token 余额扣减不符 | BILL-01~11 |
| A03 | 商业缺口/P0 | `server/app/services/billing.py` 模块说明 | 定价及兑换存在，未接真实支付网关；不是在线可收费产品 | BILL-02/08 |
| A04 | 配置割裂/P0 | `server/app/routers/admin.py` 797 `CONFIG_WHITELIST`、816–918；`server/app/config.py` | 管理配置白名单仅 site_name/exam_date/exam_year/registration_open；价格、AI预算、功能等多在环境变量 | OWN-01~08 |
| A05 | AI 门控/P0 | `server/app/routers/ai.py` `require_ai_setup/prepare_chat/enabled` | 免费用户仍要自行配置 Key；平台默认模型不可直接用；模型供应商知识转嫁给学习者 | AI-01/02 |
| A06 | 导航/P0 | `web/src/router/navigation.js` desktopLinks/mobileLinks；`router/index.js` | AI 已有 `/ai`，却不在主导航；任务在复盘，复试调剂混入“我的” | UX-01 |
| A07 | 后台/P1 | `web/src/components/AdminNav.vue` links 5项；`AdminOperationsView.vue`；`server/app/routers/admin.py` | 用户治理有基础，缺少模型、额度、订单、活动、页面发布等统一经营视图；新旧后台需求错位 | OWN-01~08 |
| A08 | 权限/P1 | `web/src/router/access.js` `adminOnly`；`server/app/models/account.py` role | 主管理员强制跳后台、普通角色粒度有限；Owner 体验验证与管理上下文混杂 | ID-01/02 |
| A09 | 数据/P1 | `server/app/models/learning.py`；`models/session.py`；`models/v3.py` | JSON通用学习记录、session事实表及 v3专用表同时存在；不等于数据已损坏，但领域事实与投影边界需重建 | ARC-01/02 |
| A10 | 工程/P1 | `web/src/views/AiView.vue` 1012行、`RoomView.vue` 1115行、`AdminView.vue` 667行；`server/app/routers/v3.py` 1157行、`admin.py` 964行 | 大组件/路由承载多种职责，变更与回归成本高；不是以行数单独认定缺陷 | ARC-01 |
| A11 | 已有优势/P0 | `models/learning.py` 幂等操作与变更；`models/session.py` 计时租约；`services/task_imports.py` | 已有同步、计时事实与确认导入思路，保留语义，不直接复用旧通用数据结构 | LEARN-02/SYNC-01/AI-05 |
| A12 | 权益风险/P0 | `server/app/services/features.py` `has_feature`；`billing.py` legacy 永久 VIP；`models/account.py` vip字段 | VIP 对所有 feature 直接返回 true；未来模块新增可能无意扩大权益。历史永久会员被转换为限期的业务风险需人工审定 | BILL-03/04 |
| A13 | 工具边界/P1 | `server/app/services/ai_agent.py` `MY_DATA_SECTIONS`、`my_data`（房间结果包含 code）、`execute_tool` | 本人读取与对模型输出数据最小化不是同一件事；邀请凭据不应进入外部模型。静态暴露风险，需测试具体可见性 | AI-03/SEC-01 |
| A14 | 乱码风险/P1 | `web/src/api/http.js` 134–176；`web/src/utils/markdown.js`；`components/AiAnswer.vue` | 已使用增量 TextDecoder；未显式 EOF flush，SSE 只取首条 data 行，JSON 解析失败静默忽略，正则 Markdown 与流式整段重建增加异常可能；无法由此认定已复现中文乱码或唯一根因 | AI-08/QA-09 |
| A15 | 范围冲突/P1 | README、旧 PRD §1 排除视频；`server/app/routers/room_media.py` WebSocket signaling、`RoomMedia.vue` | 存在信令实现不等于音视频可上线。重新隔离能力，TURN/SFU/隐私验收前不开启 | SOC-04 |
| A16 | 注册规则/P1 | `server/app/routers/admin.py` `update_config`；`config.py` `auth_password_only` | 后台有注册开关，但密码内测总开关强制拒绝开放；Owner 应看到有效配置及原因，而非以为保存等于生效 | OWN-02/ID-01 |
| A17 | 付费与业务耦合/P1 | `web/src/views/AiView.vue` 376、822 | 已生成草稿的导入按钮受当前 access 状态影响；新规范不因用完余额禁止提交已生成有效草稿 | AI-05/BILL-06 |
| A18 | 归日/P1 | README 时间说明；PRD §3；`models/session.py` | UTC 存储、UTC+8学习归日有明确约定，应保留并区分订阅周期，不把浏览器时区当业务权威 | LEARN-02/BILL-03 |
| A19 | 风险披露/P1 | README “非商用；不承诺数据安全” | 原产品不承担商业级保障，新产品若收费需订单、退款、恢复、安全及服务承诺的实际证据 | SEC-01/OPS-01 |

## 旧功能处置规则
保留成熟的领域语义（计时暂停、复习、任务确认、资料审核、账号隔离、隐私）；替换重复事实源、旧 BYOK 主链、按次计费、拼接式导航和 Owner CRUD 主设计；暂时封存未具备验收条件的媒体、旧全站小组、积分玩法等。所有封存能力可有未来规范但不可展示假入口。历史规则文件仅供迁移，不能被编码代理当作并列需求。


---
