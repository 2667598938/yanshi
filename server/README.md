# 研时后端（yanshi-server）

「研时」考研学习平台的 FastAPI 后端：账号、离线同步、番茄 / 任务 / 错题、资料库、社区、多房间自习室、站内消息、VIP 与后台管理、AI 助教（含 SSE 流式输出）。

完整安装、前端启动与仓库规范见根目录 [README.md](../README.md)。

## 技术栈

FastAPI + SQLAlchemy 2 + Alembic + Pydantic v2 + PyJWT + bcrypt + httpx + pyvips（libvips）+ boto3。
当前使用SQLite单机单worker；MySQL尚需补驱动与专项验收。限流、验证码、登录锁定和一次性票据由PersistentTransientStore在数据库中持久化并事务消费。

## 功能模块

| 模块 | 说明 |
|---|---|
| 账号 | 公开开放 QQ 邮箱验证码、密码登录和 QQ 邮箱注册；微信/QQ/手机号/GitHub 代码保留但默认关闭；忘记密码走邮件；JWT access/refresh可旋转、锁定与审计 |
| 数据同步 | 本地优先：`learning_records` + `learning_operations`；expectedRevision 乐观并发、operationId 幂等、软删、配额 |
| 学习数据 | 科目、番茄记录、任务、错题（艾宾浩斯）、错误类型、梦校关系 |
| 自习室 | 公开 / 私密房间、6 位房间码、房主改名 / 换码 / 踢人 / 解散、心跳在线、留言板、目标墙、房间排行 |
| 资料库 | VIP 发布、非 VIP 链接脱敏、点赞、收藏（支持离线同步） |
| 社区 | 动态、二级评论、管理员删除并通知、励志区投稿 / 审核、梦校墙数据 |
| 站内消息 | 列表 / 未读数 / 已读；审批与审核结果站内信 + 邮件双通道 |
| AI | 管理员配置凭据和授权模型。LiteLLM 转换 OpenAI 兼容和 Anthropic 请求。研时负责路由、限流、熔断、安全出站、钱包结算、原生 SSE 和审计 |
| 后台 | 概览、成员与封禁、邀请码、功能申请审核、公告、内容审核、审计日志、站点配置、数据导出 |

## 目录结构

```text
server/
├─ app/
│  ├─ main.py / config.py / database.py / deps.py / errors.py
│  ├─ models/     账号、系统、同步、自习室、内容、附件、AI
│  ├─ schemas/    入参校验
│  ├─ routers/    auth / public / sync / rooms / resources / posts / inspirations / messages / ai / admin …
│  ├─ services/   同步、自习室、AI、邮件、附件、消息
│  └─ tests/      pytest 端到端测试（独立临时 SQLite，mock 外部服务）
├─ alembic/versions/  数据库迁移
├─ scripts/          冒烟、备份、清理脚本
├─ deploy/           yanshi.service / Nginx / 部署步骤
├─ docs/ARCHITECTURE.md
├─ requirements.txt / .env.example
├─ init-db.bat / start-dev.bat
```

## 本地启动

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

也可直接运行 `init-db.bat` 与 `start-dev.bat`。

- Swagger：http://127.0.0.1:8000/docs
- 初始管理员：`.env` 的 `ADMIN_EMAIL` / `ADMIN_PASSWORD`（仅首次 seed 生效；密码留空会随机生成并打印一次）
- 开发验证码：打印到控制台并落 `data/mail/`

## 接口一览（前缀 `/api/v1`，统一响应 `{code,message,data}`）

- 公共：`GET /config/public`、`/announcements`、`/legal`
- 认证：`/auth/email-code|email-login|register|login|refresh|logout|reset-password|me`、`/auth/oauth/*`、`/auth/phone/*`
- 用户：`PUT /users/me`、`PUT /users/me/password`
- 同步：`GET /sync/records`、`POST /sync/commands`
- 自习室：`/rooms` 列表 / 创建、`/rooms/{id}` 详情 / 加入 / 退出 / 管理、`/rooms/join-by-code`、心跳、留言、目标、排行；兼容旧 `/room`
- 资料：`/resources` CRUD、点赞、收藏（`PUT` 为幂等收藏）
- 社区：`/posts`、`/posts/{id}/comments`、`/inspirations`、`/admin/inspirations`
- 消息：`GET /messages`、`/messages/unread-count`、已读操作
- AI 用户入口包括 `GET /ai/catalog`、`POST /ai/quotes`、`POST /ai/runs`（SSE）、`GET /ai/runs/{run_id}/receipt` 和 `GET /ai/wallet`
- 后台：`/admin/overview|members|requests|invites|announcements|audit-logs|config|export`

除公共接口外，请求头需带 `Authorization: Bearer <access_token>`。

## 平台 AI 网关

通过后台的“渠道与密钥”管理连接，发现模型后先核对能力、预算与费率，再按授权探测和发布。生成型探测可能产生费用。普通用户不能写入平台凭据。旧的个人凭据写入和旧聊天入口均有服务端拦截。

平台使用锁定的 LiteLLM Python 包。SDK 离线执行请求转换，无需启动 LiteLLM Proxy 或单独配置 Redis。限流计数和熔断状态沿用研时数据库的共享事务。管理员按渠道设置每分钟上限、连续异常阈值和冷却秒数。每分钟上限或异常阈值为 0 时关闭相应策略。

指定模型 UUID 时锁定选择。选择自动模式时，已限流或正在冷却的主渠道可由已授权的备用模型承接。只有确认请求尚未发出并通过费用与权限复核时，运行中才可切换一次。已发送或状态不明的请求不会自动重发。

自动报价会记录当时可用的备用模型及其模型和渠道版本。修改备用配置后，原主模型仍可正常使用时，旧报价可继续走主模型。用户需要重新报价才能使用新的备用配置。升级前缺少版本记录的报价也遵循这一限制。

更换平台或升级依赖后，在 server 目录运行以下离线回归，核对 [AI 接口合同](../docs/ai-sprint/20261207/API-CONTRACT.md) 和 [路由取舍与回归记录](../docs/specification-baseline/evidence/20261228-ai-gateway-route-safety/README.md)。

```sh
python -m pytest -q app/tests/test_ai_litellm.py app/tests/test_ai_gateway_failover.py
```

## 常用命令

```powershell
.venv\Scripts\python.exe -m pytest -q                    # 全量测试
.venv\Scripts\python.exe -m alembic upgrade head         # 应用迁移
.venv\Scripts\python.exe -m alembic revision --autogenerate -m "说明"
.venv\Scripts\python.exe scripts\e2e_smoke.py            # 全链路 HTTP 冒烟（需本地服务）
.venv\Scripts\python.exe scripts\backup.py               # SQLite + 图片备份
```

测试会自建临时数据库并 mock AI，不会访问真实网络。

### 复核依赖审计

在 `server` 目录使用单独的 Python 3.12 虚拟环境。CI 先从头解析应用依赖，避免审计环境预装的包从 pip 安装计划中消失。再逐项扫描四份锁文件的固定版本，包括测试工具。第二次扫描直接读取版本，哈希安装和依赖解析仍由其他步骤验证。两次扫描都需要访问漏洞库，发现漏洞或无法收集依赖时会阻断 CI。

```bash
python -m pip install pip-audit==2.10.1
PIP_IGNORE_INSTALLED=1 python -m pip_audit -r requirements.lock --require-hashes --strict
python -m pip_audit --disable-pip --require-hashes --strict \
  -r requirements.lock -r requirements-postgresql-ci.lock \
  -r requirements-browser-ci.lock -r requirements-ruff-ci.lock
```

### 隔离 PostgreSQL 和浏览器回归

在 Linux x86_64、Python 3.12、Docker 可用的环境进入 `server` 并激活虚拟环境。测试使用固定摘要的 PostgreSQL 17.12 镜像，首次拉取镜像及安装依赖需要网络。容器禁用网络，通过临时 Unix 套接字连接，退出时清理容器与数据卷。

```bash
python -m pip install --require-hashes -r requirements.lock -r requirements-postgresql-ci.lock
bash scripts/check_postgres_room_migration.sh --tb=short
bash scripts/check_postgres_room_migration.sh --runtime --tb=short
bash scripts/check_postgres_room_migration.sh --wallet --tb=short
```

第一条脚本命令执行 106 条合成成员记录的升级、回退与再升级。第二条先将空库迁移至 Alembic head，再为每个接口测试复制一份独立数据库，验证入房、席位并发、房间类型转换、逐房授权、位置接管、乱序心跳和在线计数。该模式跳过 ORM 自动建表，测试不会补齐迁移遗漏的表。第三条为配额和钱包并发用例启动独立临时库，覆盖普通 SQLite 测试默认跳过的场景。

浏览器专项需要先在 `web` 目录执行 `npm ci` 和 `npm run build`。回到 `server`，在同一虚拟环境中安装 Playwright，指定本机 Chromium。也可用 `python -m playwright install chromium` 安装浏览器后省略下方三个浏览器路径环境变量。

```bash
python -m pip install --require-hashes -r requirements-browser-ci.lock
export ROOM_CHROMIUM=/usr/bin/chromium MISTAKE_CHROMIUM=/usr/bin/chromium
bash scripts/check_postgres_room_migration.sh --browser \
  app/tests/sync_conflict_browser_check.py app/tests/mistake_review_browser_check.py \
  app/tests/mistake_images_browser_check.py -vv --tb=short
(cd ../web && AI_ADMIN_CHROMIUM=/usr/bin/chromium AI_ADMIN_BROWSER=1 npx --no-install vitest run tests/ai-admin-browser.test.js)
```

浏览器专项启动临时本机服务，用两个合成账号和三个独立浏览器上下文检查断网、恢复、接管、刷新和退出。测试保留真实的 90 秒失联窗口，观察端轮询会带来数秒延迟。运行时无需生产账号或外部服务。

同一套件在 390 和 1280 像素宽度下复用浏览器本地存储，验证两名用户切换前后的每日目标、休息日、考试日期、自建节点和梦校目录恢复。仅复测这些场景可执行 `bash scripts/check_postgres_room_migration.sh --browser -k test_goal_school_and_exam_survive_account_switch`。

`--runtime`、`--wallet` 或 `--browser` 放在首个参数，其余参数传给 pytest。可追加 `--junitxml=/tmp/room-runtime.xml` 保存结果。直接运行普通 pytest 仍使用 SQLite。

## 上线

当前Azure环境采用[Compose部署手册](../deploy/azure/README.md)：保留已有Nginx/Certbot、私有镜像digest、单worker、持久卷及备份恢复。systemd备选见`deploy/部署步骤.md`。
