# 研时（yanshi）

从[四通道协议](docs/specification-baseline/COLLABORATION-PROTOCOL.md)和[任务流程](docs/specification-baseline/management/NEXT-TASK.md)进入。各通道独立工作，按 PR 交付。

> **重建工程入口（2026-12-02）**：[统一工程规范总索引](docs/specification-baseline/ENGINEERING-INDEX.md) · [豆包唯一开发入口](docs/specification-baseline/DOUBAO-START-HERE.md)。以下旧项目说明保留为既有实现资料，不代表新规范已实现；R1-01A/B 原始成果已归档，远端全量回读及历史资产处置见总索引；缺失合同不得自行补写或实施。

当前改造规则：[界面、图片存储、房间和开放配置 #53–#61](docs/upgrade-53-61.md)。主管理员仅使用后台；生产可使用本地持久图片，不强制七牛。

面向考研人的本地优先学习工具：番茄专注、任务清单、艾宾浩斯错题本、自习室、资料库、研友动态与 AI 助教。

前端 Vue 3 + Vite，后端 FastAPI + SQLAlchemy + Alembic。学习数据先写本机 IndexedDB，再通过同步引擎增量上云；断网也能继续计时、记错题、发草稿动态和收藏资料。

> 本项目为个人学习作品，已包含商业化模块；对外收费、真实支付与开票须另行完成主体资质、支付商户与合规审查。不承诺数据安全，请自行做好备份。

## 功能概览

登录页最新改为[Q版像素学习小屋](docs/pixel-login-2026-10-28.md)：原创插画、奶油绿像素窗口、电脑双栏与手机单列，保留真实账号流程。

2026-10-28 更新：[AI阅读空间、新Logo与酒红暖金开场](docs/neural-ai-and-brand-2026-10-28.md)、[登录准入](docs/brand-opening-and-admission-2026-10-28.md)、[设置同步与电脑端完善](docs/desktop-sync-repair-2026-10-28.md)。AI深色优先并支持浅色/系统主题；单文件动效演示在 `web/public/previews/ai-neural.html`。业务页要求登录，注册入口遵循后端开关；首次访问有可跳过的3.8秒开场。

- **番茄钟**：倒计时 / 正向计时、暂停与超时保护、自定义长休、按学习内容统计与年度热力图
- **任务与错题本**：任务计划 / 验收；错题拍照、自定义错误类型、艾宾浩斯复习
- **离线同步**：番茄记录、任务、错题、收藏、动态草稿走本地队列，联网自动同步，冲突可手动裁决
- **自习室**：公开 / 私密房间、6 位房间码、房主改名 / 换码 / 踢人 / 解散、心跳在线、留言板、目标墙、房间排行；音视频房支持 6 人 mesh 或 25 人 LiveKit SFU
- **好友房间共享**：自己建房邀请朋友，不限四人；凭邀请或房主审批并确认共享的成员互看学习数据，不同房间隔离；建账号不入房。隐私模式由后端隐藏状态/任务/错题/统计，AI会话和密钥永远私有
- **个人梦校与时间节点**：不限7所，自定义多图/排序；多个个人倒计时、节点寄语及随机文案
- **资料库**：VIP 发布、非 VIP 链接脱敏、点赞与收藏
- **社区**：动态与二级评论、励志区投稿审核、梦校墙
- **AI 助教** 支持考研答疑、作文批改、计划和复盘。管理员统一管理凭据，用户从授权目录选择文本模型或使用自动路由。平台保留额度、钱包、流式回复和用量核对。详见[网关运行说明](server/README.md#平台-ai-网关)。
- **账号与会话**：公开登录开放 QQ 邮箱验证码、账号密码和 QQ 邮箱注册；微信/QQ/手机号/GitHub 登录代码保留，默认关闭，待凭证齐全并联调后再启用。access token 仅驻内存，refresh token 只放 httpOnly Cookie；登录默认“保持登录”30 天滑动续期，关闭浏览器再打开仍可恢复，取消勾选则改为浏览器会话 Cookie；每个账号使用独立本地库，换号不串数据
- **账号与后台**：忘记密码、站内消息、VIP / 邀请码、功能申请、内容审核、审计日志
- **营销活动**：后台活动规则、定向资格、自动/人工奖励、Token/会员/优惠券/功能权益、预算与真实统计；用户活动中心与站内通知
- **登录渠道开关**：`AUTH_CHANNELS=email` 只开放 QQ 邮箱验证码/密码/注册；`AUTH_PASSWORD_ONLY=true` 仅作应急回退。微信/QQ/手机号/GitHub 只有凭证齐全且显式加入 `AUTH_CHANNELS` 才展示和可用
- **开放与运维**：首次初始化默认开放 QQ 邮箱注册，账号上限100人（含管理员，可调）；生产开放注册前必须配置 SMTP。房间类型由后端开关控制；手机号绑定、持久邮件重试、迁移就绪检查、校验备份与恢复到新目录

当前尚有部分实现、未实现和缺陷，不能按全需求完成交付；2026-12-09 新增 25 人 LiveKit SFU 音视频房（服务未部署）、帮助/公告可视化 HTML、客服上下班打卡与首响/解决 SLA、帮助文章/反馈 FTS5 全文索引；2026-12-08 新增会员/Token 商品、沙箱订单履约、退款、财务流水、客服工单、默认人工交易模式、运营联系方式、人工订单审核/履约/退款、动态会员套餐字段，以及营销活动规则、奖励发放、优惠券和真实统计、定向公告发布与站内送达/真实已读、帮助中心分类/文章/检索/反馈处置、客服响应时长、运营驾驶舱、用户分群与分群定向触达、网站装修版本、SSE 实时公告与消息、在线支付适配器（真实扣费默认关闭，微信/支付宝退款申请与查询结果已接入后台）、折扣券订单抵扣、锁超时释放与正确展示；运行说明见[commerce-support-operation.md](docs/commerce-support-operation.md)、[manual-commerce-operation.md](docs/manual-commerce-operation.md)与[marketing-operation.md](docs/marketing-operation.md)、[notice-operation.md](docs/notice-operation.md)、[help-center-operation.md](docs/help-center-operation.md)、[cockpit-operation.md](docs/cockpit-operation.md)、[user-segments-operation.md](docs/user-segments-operation.md)、[site-appearance-operation.md](docs/site-appearance-operation.md)、[realtime-events-operation.md](docs/realtime-events-operation.md)、[payment-operation.md](docs/payment-operation.md)、[coupon-settlement-operation.md](docs/coupon-settlement-operation.md)、[support-attachment-operation.md](docs/support-attachment-operation.md)、[support-rating-operation.md](docs/support-rating-operation.md)、[support-assignment-operation.md](docs/support-assignment-operation.md)、[help-feedback-operation.md](docs/help-feedback-operation.md)、[support-response-operation.md](docs/support-response-operation.md)。真实微信/支付宝未联调，在线收款保持关闭。2026-12-08 的队列、矩阵、F5 与生产状态对账见[RECONCILIATION-2026-12-08.md](docs/specification-baseline/management/RECONCILIATION-2026-12-08.md)。有效规则见[当前规则](docs/design-2026-10-25/PRD-当前规则.md)；功能范围、统一测试步骤及真实服务待验项见[统一验收清单](docs/acceptance-checklist.md)和[开发进度](docs/implementation-status.md)。25 人 SFU 音视频房已接入代码，但 LiveKit 服务、域名/TLS 与真实多人验收尚未完成；未部署时保持关闭。

## 目录结构

```text
yanshi/
├─ server/                  FastAPI 后端
│  ├─ app/
│  │  ├─ models/            数据模型（账号、同步、自习室、内容、AI…）
│  │  ├─ schemas/           Pydantic 入参
│  │  ├─ routers/           接口路由
│  │  ├─ services/          业务与同步 / AI / 邮件 / 附件
│  │  └─ tests/             pytest 端到端测试
│  ├─ alembic/versions/     数据库迁移
│  ├─ scripts/              冒烟、备份、清理脚本
│  ├─ deploy/               systemd / Nginx 部署参考
│  ├─ requirements.txt
│  ├─ .env.example
│  ├─ init-db.bat           Windows 一键迁移 + 初始化
│  └─ start-dev.bat         Windows 一键启动后端
├─ web/                     Vue 3 前端
│  ├─ src/{views,components,stores,sync,api,db,utils}
│  ├─ vite.config.js        开发端口 27341，/api 代理到 8000
│  └─ package-lock.json
├─ .github/workflows/ci.yml 后端测试 + 前端构建
└─ .gitignore               前后端统一忽略规则
```

## 快速开始

### 前置要求

- Python **3.12+**
- Node.js **22+**（Vite 8 要求 Node 20.19+ / 22.12+）
- Git

### 1. 启动后端

> 图片处理使用锁定的 pyvips 和 pyvips-binary。升级时请新建干净的虚拟环境，避免遗留 Pillow。安装后检查原生库版本和 JPEG、PNG、WebP 编解码能力。

```powershell
cd server
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install --require-hashes -r requirements.lock
python -I scripts/check_image_codecs.py
python -m pip check
Copy-Item .env.example .env
python -m alembic upgrade head
python -m app.seed
python -m uvicorn app.main:app --reload --host 127.0.0.1 --port 8000
```

macOS / Linux 把激活命令换成 `source .venv/bin/activate`，复制换成 `cp .env.example .env`。

- 接口文档：http://127.0.0.1:8000/docs
- 管理员账号取自 `.env` 的 `ADMIN_EMAIL` / `ADMIN_PASSWORD`；`ADMIN_PASSWORD` 留空时首次 seed 会随机生成并只打印一次，请在该次输出中查看
- 开发模式验证码不会发邮件，而是打印到后端控制台并落到 `server/data/mail/`

Windows 也可以用 `server\init-db.bat`（迁移 + seed）和 `server\start-dev.bat`（启动）。

### 2. 启动前端

```bash
cd web
npm ci
npm run dev
```

打开 http://localhost:27341 。开发环境下 `/api` 会由 Vite 代理到 `http://127.0.0.1:8000`，无需额外配置跨域。

## 配置说明（server/.env）

`.env` 已被统一忽略，仓库只保留 `.env.example`。常用项：

| 变量 | 说明 |
|---|---|
| `ENVIRONMENT` | `development` / `test` / `production` |
| `DATABASE_URL` | 当前已验收 SQLite 单机单 worker；MySQL 需另配驱动、迁移与并发验收 |
| `JWT_SECRET` | 生产必须填写随机长串；开发留空自动生成 `data/jwt.key` |
| `AUTH_PASSWORD_ONLY` / `AUTH_CHANNELS` | 默认 false + `email`：开放 QQ 邮箱验证码/密码/注册；true 仅作应急回退。其他渠道需凭证齐全并显式加入 |
| `AUTH_EMAIL_DOMAINS` | 邮箱验证码允许的域名，默认 `qq.com`；留空表示不限制 |
| `REGISTRATION_OPEN` / `ACCOUNT_MAX_USERS` | 首次初始化默认开放 QQ 邮箱注册；已有库注册开关由后台管理，生产还要求 SMTP 可用 |
| `FEATURES` | 后端功能和房间类型开关，视频/云端类型默认关闭 |
| `SMS_*` | 腾讯云验证码短信；生产必须真实配置后才能启用phone渠道 |
| `ADMIN_EMAIL` / `ADMIN_PASSWORD` | 初始管理员，仅在首次 seed 时生效 |
| `MAIL_CONSOLE` / `SMTP_*` | 开发打印验证码；生产配置 QQ 邮箱 SMTP |
| `IMAGE_STORAGE` / `QINIU_*` | `local` 或 `qiniu`（七牛 Kodo） |
| `VOLC_*`（旧配置） | 平台网关的供应商连接和凭据由管理员在后台维护 |
| `AI_KEY_ENC_SECRET` | 平台凭据的 AES-256-GCM 主密钥。生产环境至少 32 字符，必须与 JWT 密钥不同 |
| `AI_ISOLATED_WALLET_ENABLED` / `AI_ISOLATED_FREE_ENABLED` | 控制平台钱包调用及免费模式，默认关闭。限额、预算与费率由平台核验 |
| `AI_EGRESS_PROXY_URL` | 可选的受管 HTTP CONNECT 代理。网关仍校验公网目标、固定连接 IP 并验证 TLS |
| `AI_PROBE_DAILY_LIMIT` / `AI_PROBE_DAILY_BUDGET_MINOR` / `AI_PROBE_CURRENCY` | 管理员生成型探测的每日次数、最小货币单位预算和币种 |
| `AI_VISION_ENABLED` | 图片站点开关。当前钱包聊天仅允许文本 |

## 数据库与迁移

```powershell
cd server
python -m alembic current                 # 当前版本
python -m alembic upgrade head            # 应用全部迁移
python -m alembic revision --autogenerate -m "说明"   # 修改模型后生成迁移
python -m alembic downgrade -1            # 回退一步
```

迁移前后请备份本地数据库；生产切换 MySQL 时先用同一套迁移在测试库跑通。

## 测试与构建

```powershell
cd server
python -m pytest -q

cd ..\web
npm test
npm run build
```

- 后端测试使用临时 SQLite 与 mock AI，不会访问真实网络。
- 前端回归测试使用 Vitest + fake-indexeddb，覆盖实际 Dexie 库、Pinia store、账号切换、图片补传与备份序列化。
- CI（[.github/workflows/ci.yml](.github/workflows/ci.yml)）在 push / PR 到 `main`、`dev` 时执行：后端迁移可执行性 + 全量 pytest；前端 `npm ci` + `npm test` + `npm run build`。
- 较早修复的数据兼容与人工验收记录见 [历史修复说明](docs/phase0-acceptance.md)，当前规则以本文链接的统一验收清单为准。
- 回归数量与最终提交检查结果以 GitHub CI 为准；CI包含依赖安全审计、Linux容器构建、迁移、反向代理、Secure Cookie与备份恢复冒烟。真实SMTP/七牛/AI供应商另按统一清单验收。

## 分支与提交规范

- `main`：稳定分支，只接受通过检查的合并
- 从最新 `origin/main` 按通道建分支，目标为 `main`。旧 `dev` 停用。
- 提交信息使用类型前缀：`feat` / `fix` / `docs` / `refactor` / `style` / `chore` / `test`

```bash
git fetch origin
git switch -c web/room-invite origin/main
# 开发、测试、提交
git push -u origin web/room-invite
```

## 部署

当前发布目标为[阿里云 ECS Compose](deploy/aliyun/README.md)。宿主 Nginx 管理 80/443，转发到回环端口 18080。发布前按[上线清单与发布记录](docs/specification-baseline/management/RELEASE-CHECKLIST.md)核实实际主机、完整 SHA、两个镜像摘要、异地恢复、回滚和真机验收。生产操作须另获授权。

[Azure](deploy/azure/README.md) 是备选路径。[镜像工作流](.github/workflows/release-azure.yml)仍可晋级 GHCR 标签并有条件部署 Azure。无生产授权时合并标题保留 `[images only]`，回读 images 结果和 deploy 跳过状态。阿里云的人工确认变量仅约束阿里云脚本。

不使用容器时，可另选 `server/deploy/` 的 systemd 方案。两套方案不要同时写同一数据库。通用要点：

1. 生产 `.env` 使用独立数据库与强随机 `JWT_SECRET`，不要提交
2. 前端 `npm run build` 后将 `web/dist` 交给 Nginx 同源托管
3. 后端由 systemd 常驻，Nginx 反向代理 `/api` 与 `/health`
4. 配置 HTTPS、图片存储与每日备份后再对外提供服务

## 常见问题

- **端口被占用**：前端固定 `27341`（`strictPort`），后端默认 `8000`；先停止旧进程再启动。
- **时间显示偏差**：后端统一存 UTC，学习统计归日统一按 UTC+8；不要直接截取UTC字符串或用设备时区改变业务日期。
- **管理员密码忘了**：`ADMIN_PASSWORD` 只在首次 seed 生效；可在数据库重置密码哈希，或用后台其他管理员账号重置。
- **离线数据没有同步怎么办？** 联网并登录原账号，打开「我的 → 数据与关于 → 立即同步」。如果提示有多个本机版本，请留在此页核对，其他记录可以继续同步。
- **怎么核对多个本机版本？** 展开待核对的任务、科目或个人时间节点，比较「本机当前版本」与其他版本。同名科目要看归档状态，同名节点要看日期和寄语。确认选择会丢弃这条记录的其他本机版本。拿不准时点「取消」，保留全部版本。如果云端已有更改，同步时还需单独核对。
- **没有选择按钮怎么办？** 只有尚未同步、能匹配本机内容且没有在途请求或云端冲突的上述记录才可能开放选择。看到「暂时无法在此选择」时请保留本机数据，不要清除浏览器存储或手动修改同步队列。

## 更多文档

**[唯一项目状态入口](docs/specification-baseline/management/STATUS.md)** 汇总开放问题、合并与发布门禁。历史进度文档保留供追溯。

- 当前架构基线（v4.0，2026-10-25）：[server/docs/ARCHITECTURE.md](server/docs/ARCHITECTURE.md)
- 产品 / 数据 / 同步设计原文：[docs/design-2026-10-25/](docs/design-2026-10-25/)
- 历史四人版架构（仅存档）：`server/docs/ARCHITECTURE-v3-4person-HISTORICAL.md`
- 阿里云目标：[deploy/aliyun/README.md](deploy/aliyun/README.md)；Azure 备选：[deploy/azure/README.md](deploy/azure/README.md)；systemd 备选：`server/deploy/部署步骤.md`
- 发布就绪与未完成清单：[release-readiness-2026-12-09.md](docs/release-readiness-2026-12-09.md)
- 前端说明：[web/README.md](web/README.md)

当前共享规则、旧数据升级与验收：[好友房间说明](docs/room-sharing-2026-10-29.md)。旧“全站小组1”和“固定四人”不再生效。

## 许可

本仓库为专有代码，**保留所有权利**。未经版权持有人书面许可，不得复制、修改、分发、托管或商用。第三方依赖按各自许可证执行，清单见 `server/requirements.lock` 与 `web/package-lock.json`；完整条款见 [LICENSE](LICENSE)。
