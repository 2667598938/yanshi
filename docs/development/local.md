# 本机开发

[返回文档导航](../README.md) · [模块地图](modules.md) · [验证和提交](../../CONTRIBUTING.md)

按[主线 CI](../../.github/workflows/ci.yml)使用 Python 3.12 和 Node.js 22，Node 至少 22.12。下面从仓库根目录打开两个终端，只使用开发数据。首次初始化前先核对本地 `.env` 和终端里的 `DATABASE_URL`，避免连接生产库。

## 终端一 · 启动后端

Windows PowerShell 可直接调用虚拟环境解释器。

```powershell
Set-Location server
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install --require-hashes -r requirements.lock
if (-not (Test-Path -LiteralPath .env)) { Copy-Item -LiteralPath .env.example -Destination .env }
.\.venv\Scripts\python.exe -m alembic upgrade head
.\.venv\Scripts\python.exe -m app.seed
.\.venv\Scripts\python.exe -m uvicorn app.main:app --reload --host 127.0.0.1 --port 8000
```

macOS 或 Linux 使用以下命令。

```bash
cd server
python3.12 -m venv .venv
. .venv/bin/activate
python -m pip install --require-hashes -r requirements.lock
test -f .env || cp .env.example .env
python -m alembic upgrade head
python -m app.seed
python -m uvicorn app.main:app --reload --host 127.0.0.1 --port 8000
```

首次创建管理员时，若未配置 `ADMIN_PASSWORD`，请留意 seed 的一次性终端输出。已有管理员不会因重新 seed 自动改密。开发环境开启 `MAIL_CONSOLE` 时在本机查看验证码。数据库和邮件内容不要提交。

## 终端二 · 启动 Web

```bash
cd web
npm ci
npm run dev
```

打开 [Web 首页](http://localhost:27341) 和 [后端文档](http://127.0.0.1:8000/docs)。[Vite](../../web/vite.config.js) 固定监听 27341，代理 `/api` 和 `/health`。后端端口不同时，在启动前设置 `YANSHI_DEV_API_ORIGIN`。

## 查配置

以[环境示例](../../server/.env.example)、[服务端设置](../../server/app/config.py)及[部署示例](../../deploy/aliyun/server.env.example)为准。不要复制生产密钥到本地验收环境。

| 范围 | 核对项 |
| --- | --- |
| 数据 | 开发默认 SQLite。迁移前备份，用 `python -m alembic current` 查版本。还原实验在隔离目录进行。 |
| 登录 | `AUTH_CHANNELS`、`AUTH_EMAIL_DOMAINS`、`AUTH_PASSWORD_ONLY`、`REGISTRATION_OPEN`、`ACCOUNT_MAX_USERS` 与后台开关共同决定可用流程。 |
| 文件 | `IMAGE_STORAGE` 可选本地或七牛。检查存储路径、可用磁盘与上传授权。 |
| AI | `AI_ISOLATED_WALLET_ENABLED` 默认关闭。核对后台渠道、模型上架、账号授权、余额和预算。免费策略另查 `AI_ISOLATED_FREE_ENABLED`。生产需要独立的 `AI_KEY_ENC_SECRET`。 |
| 交易 | `COMMERCE_PAYMENT_MODE` 与 `COMMERCE_ONLINE_ENABLED` 分别控制模式和在线开关，见[支付说明](../operations/payment-operation.md)。 |
| 房间 | `ROOM_SFU_ENABLED` 还依赖 LiveKit 和域名配置，见[音视频说明](../operations/sfu-room-operation.md)。 |

## 常见问题

- 页面能开但请求失败时先核对 `/health`、后端端口、Vite 代理与当前账号。
- 离线记录没有同步时检查账号所属的 IndexedDB、`outbox` 和冲突状态。保留源记录再重试，避免清空浏览器数据。
- 时间相关回归同时检查 UTC 持久化与 UTC+8 学习日归属，覆盖跨午夜和恢复。
- 发布前按[阿里云手册](../../deploy/aliyun/README.md)检查持久卷、镜像摘要、备份与恢复。服务启动成功只能证明当前环境可启动。
