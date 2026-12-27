# 本地环境

## 快速开始

### 前置要求

- Python **3.12**
- Node.js **22.12+**（CI 使用 22 系列）
- Git

### 1. 启动后端

```powershell
cd server
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install --require-hashes -r requirements.lock
if (!(Test-Path .env)) { Copy-Item .env.example .env }
python -m alembic upgrade head
python -m app.seed
python -m uvicorn app.main:app --reload --host 127.0.0.1 --port 8000
```

macOS / Linux 把激活命令换成 `source .venv/bin/activate`，复制换成 `cp -n .env.example .env`。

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

## 私人 PDF 文字层

先执行迁移至 ce46b8a31d72，再启用 PDF 入口，沿用已锁定的 PyMuPDF。按本人、资料及版本保存正文、物理页码和文件摘要。解析进程不继承渠道凭据，不调用外部服务，不保留原文件。最多 8 MiB、80 页和 50000 个码点。空白页保留页码，纯扫描件和加密件拒绝导入。删除资料后页码表随原版本级联清理。已有页码时拒绝降级，回退应用须保留数据和表结构。

## PostgreSQL 隔离回归与换机恢复

在仓库根目录使用 Python 3.12 虚拟环境。PostgreSQL 固定入口需要 Linux x86_64、Bash 和 Docker。脚本启动禁用外部网络的临时数据库，在容器内调用配套版本的 PostgreSQL 工具，宿主机无需另装客户端。

```bash
python -m pip install --require-hashes -r server/requirements.lock -r server/requirements-postgresql-ci.lock
(cd server && python -m pytest -q app/tests/test_study_recovery.py app/tests/test_backup_restore.py app/tests/test_postgres_recovery_guard.py app/tests/test_help_integrity.py)
bash server/scripts/check_postgres_room_migration.sh
```

固定入口同时覆盖资料检索、反馈鉴权、独立额度并发、错因上限、双设备在场和 AI 任务回执。额度测试在单独空库迁移到当前版本后执行，每轮新建，避免历史合成账号影响结果。

发布 SQLite 隔离副本时，撤销旧会话和待用恢复工单，开启私密模式，关闭房间共享。每次启动使用新的本地签名密钥，需重新登录。仅允许单进程开发或测试演练，使用本人原有的合成密码账号。副本不沿用源渠道凭据，禁止恢复到生产配置。再次备份只读副本 uploads，命令行轮换限副本 backups。外部对象没有随包恢复，后续变更须另取可信参照复核。

SQLite 使用应用的备份包和目录校验。PostgreSQL 仅在测试中导出当前合成 schema，恢复到新建的空库，重放换机后的同步、成绩和重试回执，再清理临时库。损坏归档须导致恢复失败，源库仍可用。测试入口不接受业务库地址。应用的 `scripts/backup.py` 和 `scripts/restore.py` 仍只处理 SQLite 备份包。远端对象存储、生产恢复与回退需另外验收。

## AI 任务导入与 SQLite 消息编号

在 `server` 目录执行以下回归，使用测试创建的临时数据库。

```bash
python -m pytest -q app/tests/test_ai_message_migration.py app/tests/test_ai_task_import_lifecycle.py app/tests/test_migration_consistency.py
```

迁移 `c5f0312de7b9` 在 SQLite 重建消息表。升级前停止写入并验证备份，留出复制消息表和索引的空间。导入回执在删除会话后保留，旧版同步回执也会占用编号。已有回执时禁止直接降级，需保留新序列或恢复完整备份。PostgreSQL 表结构不变。

## 错因编号和跨设备回归

`d61c7a930ef2` 接续 `c5f0312de7b9`。仅 SQLite 重建 `user_error_types` 并启用自增序列，保留现有编号、账号、名称、创建时间和唯一约束。已经在旧库删除的编号无从推断。升级前停写、核验备份并预留重建空间，提醒设备重新读取错因列表。回退旧程序时宜保留新序列，降级会重新允许复用编号，需停写并核对旧设备待提交的操作。PostgreSQL 使用原有序列。

在仓库根目录运行。使用本地合成数据，邮件与公告窗口以测试时钟验证。真实投递和实机扫码另验。

```bash
(cd server && python -m pytest -q app/tests/test_{error_type_migration,migration_consistency,account_ai,integrity_workflows,room_device_presence_projection,ai_task_import_lifecycle,events,entitlements_jobs,attachment,contact_windows}.py)
bash server/scripts/check_postgres_room_migration.sh -vv
```

固定入口另含旧计时批次、错因旧编号、重新入房、旧计划回执与撤销、公告时段、慢批次邮件、运营素材回收与二维码附件。回收前应核对当前和历史引用以及对象备份，不能用删除引用的方式修复缺失的文件。

## 订单、营销及凭证核对

从仓库根目录执行。沿用上文隔离入口，PostgreSQL 完整套件现收集 64 项。保留前 56 项，新增工单与打卡 5 项、换券与领取重试 3 项。专库要求单独的临时库和 socket，普通 pytest 不传真实地址。

```bash
(cd server && python -m pytest -q app/tests/test_support_transactions.py app/tests/test_checkout_replay.py app/tests/test_release_commerce.py app/tests/test_order_coupons.py app/tests/test_marketing.py app/tests/test_operations.py)
bash server/scripts/check_postgres_room_migration.sh -vv
```

[首发核对单](release-phase-one.md)说明如何在只读副本核账。遇到已付未履约、凭证缺失或券锁冲突时，保留流水并交由授权人员复核。不能直接重放扣款、自动补发或解除其他订单的锁。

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
| `VOLC_*`（旧配置） | 已停用，不参与AI调用；每个用户必须配置本人Key |
| `AI_KEY_ENC_SECRET` | VIP 自填 Key 的 AES-256-GCM 主密钥；留空回退 JWT_SECRET 派生 |
| `AI_DAILY_LIMIT` | 每日请求预算；生产支持任意公网 HTTPS AI 服务商，自动拒绝本机/内网地址 |
| `AI_VISION_ENABLED` | 图片站点开关；固定拒绝通用工具和搜索调用 |

## 常见问题

- **端口被占用**：前端固定 `27341`（`strictPort`），后端默认 `8000`；先停止旧进程再启动。
- **时间显示偏差**：后端统一存 UTC，学习统计归日统一按 UTC+8；不要直接截取UTC字符串或用设备时区改变业务日期。
- **管理员密码忘了**：`ADMIN_PASSWORD` 只在首次 seed 生效；可在数据库重置密码哈希，或用后台其他管理员账号重置。
- **离线数据不同步**：确认已登录；同步队列在 IndexedDB 的 `outbox` 表，可在「我的 → 立即同步」手动触发。

## #244 隔离验证入口

- 后台需先由当前有效管理员登录，再向 `/api/v1/owner/workspace-session` 提交独立主体、密码和动态口令。设置 `WORKSPACE_SUBJECT`、`WORKSPACE_PASSWORD_HASH`（bcrypt）、`WORKSPACE_TOTP_SECRET`（独立随机密钥，至少 20 字节的 Base32 编码）。缺配置时拒绝访问。会话仅限当前登录，最长 15 分钟，可在页面锁定。找回工单另用 `OWNER_SUBJECT`、`OWNER_PASSWORD_HASH`、`OWNER_TOTP_SECRET`，五分钟会话相互隔离。不同用途分别生成密钥，不将密钥写入仓库、日志或交接包。独立的多运营员分权、密钥托管与轮换验收仍待完成。
- 已有本机 HTTP 冒烟脚本仅读取临时环境中的 `YANSHI_WORKSPACE_SUBJECT`、`YANSHI_WORKSPACE_PASSWORD`、`YANSHI_WORKSPACE_OTP` 完成第二次验证。仅可对完全隔离的合成实例使用。日常复验优先使用下述自建临时实例脚本，无需准备任何真实凭据。
- 在 web 完成 `npm run build`，以装有后端测试依赖、Playwright 和本机 Chromium 的 Python 从仓库根运行 `python tools/check_channel_consent.py`、`python tools/check_identity_consent.py`、`python tools/check_refund_recovery.py`、`python tools/check_room_consent.py`、`python tools/check_review_schedule.py`。可用 `AI_ADMIN_CHROMIUM` 指定 Chromium 可执行文件。合成渠道、沙箱订单与测试目录均不作为外部验收。
- 单独校验 SQLite 备份可在 server 运行 `python scripts/restore.py 旧备份.zip`。要补查已删除本机附件和共享授权，追加 `--target 全新隔离目录 --privacy-reference 较新可信备份.zip`。参照须由同一实例提供且覆盖目标撤权时间。两包均先校验，旧副本撤销全部刷新令牌、在途工单与房间明细授权，开启隐私模式，隔离账户凭据不一致者，清理参照中失效的本机文件。仅输出目录发生变化。返回的 files 属于原始备份清单，privacy 单列收紧范围。缺参照时普通还原仅复现历史时点。
- 两份压缩包的内部哈希不能证明来源可信。恢复目录始终保持隔离。另行核查删除日志、第三方绑定、外部对象、资金和其他新写入事实，再按流程决定是否可用。不得将历史库直接切换为线上库。旧订单没有可归属会员期的，自动冲正会拒绝，需人工核对原始履约单。

### 隔离联调中的后台授权与恢复

后台名单由受控配置 `WORKSPACE_OPERATORS` 传入 JSON 数组。每项含唯一的 `admin_id`、独立 `subject`、`password_hash`、独立 `totp_secret` 与 `access`（仅汇总 `overview` 或原有后台权限 `full`）。仍需对应管理员的有效业务会话和 MFA。配置生效后凭据或权限变化会令旧授权不匹配。空数组全部停用，未配置仅允许初始化管理员使用原单主体配置。不要把名单或凭据写入仓库。恢复工单另行授权。

SQLite 隔离恢复可在 `--privacy-reference` 之后按时间升序多次给出 `--privacy-update`，每个参数指定同源可信完整快照。只向尚不存在的新目录恢复，逐次收紧权限，传播明确的学习记录删除墓碑和附件撤销。不能据此推断最后一个快照后的删除、外部对象状态或生产可切换性。

### 隔离验证后台配置轮换

`PRIVILEGED_POLICY_REVISION` 默认 0。共享库尚未启用版本时沿用原配置。所有服务实例先完成迁移、升级到支持校验的版本并使用相同的受控密钥来源。旧代码不会识别新门禁。验证时在隔离副本为全部实例指定相同的正整数版本和相同配置。首个实例在启动时登记版本与配置指纹，后续请求在后台 MFA、后台权限、独立恢复登录及工单入口校验。旧版本、同版不同配置以及回退到 0 的实例不能签发或沿用高权限会话。普通账号登录不受此门禁影响。

凭据、角色、名单、恢复主体或签名密钥变化时，先在隔离环境验证后再统一提高版本。移除人员必须同步更新名单。保留普通用户登录和现有业务回归，检查旧工作进程授权拒绝、新工作进程重新 MFA 及审计。门禁不撤销已进入执行的事务。配置有误时只能用更高版本重新验证，不能清表或降级。恢复时用可信参照同步最高有效版本，老快照缺表需先在独立副本升级。恢复点之后的变化须另行核对。真实配置和流量操作另批。

### 核对最后参照之后的删除

仅在隔离合成数据上操作。以下命令在 server 目录中运行。旧包、参照和后续 SQLite 库必须来自同一实例，完整参照按时间升序排列。导出前先独立核实来源和备份时间。将输出的摘要另行保管，恢复端从可信记录取得摘要。清单含用户和记录标识，需要限制访问。

```bash
DATABASE_URL=sqlite:////absolute/path/later.sqlite python scripts/export_deletions.py \
  --reference last.zip --output deleted.json
python scripts/restore.py old.zip --target new-isolated-copy \
  --privacy-reference newer.zip --privacy-update last.zip \
  --deletions deleted.json --deletions-sha256 "$TRUSTED_SHA256"
```

只有一个参照时，将它用于导出和 `--privacy-reference`，省略 `--privacy-update`。导出结果中的第二版清单保留学习记录、附件及下述撤销依据。遇到同号重建时，只有明确的删除回执才视为曾删除。没有更晚可信数据时，记录恢复缺口，不能把旧状态认定为当前有效。

恢复发布到新目录后会标记隔离数据库，限制在本机开发或测试环境使用。外部对象没有打包，非本地附件只保留不可投递的隔离记录。不要将副本指向原存储，不要给演练进程配置真实渠道或网络出口。关闭演练服务后按保管规则处置演练数据，保留原备份和独立删除证据。

核验后台在途撤权可运行 `python -m pytest -q app/tests/test_workspace_security.py -k another_process`。在仓库根用 `bash server/scripts/check_postgres_room_migration.sh -k rotation_in_another_process` 核对隔离 PostgreSQL。两个解释器共享临时测试库，第二个进程在原请求通过验证后提交撤权。旧请求应返回 403，配置和版本均不改变。

### 第二版删除清单

核对恢复输出的 `privacy.deletions_format`。旧格式 1 仅支持学习记录和附件，保留兼容读取。需要核对曾关联的身份或私有实体时，须使用新的可信来源重新导出格式 2。不能修改版本号来替代证据。

新格式按账号、稳定编号和原始创建时刻核对卡片、录分、高光与快捷槽。私人原文和批注按账号、资料键、版本和标注编号匹配。失去已确认的注册凭据或身份发生变化时停用副本中的对应账号，移除撤销的外部绑定。高权限策略已变化时需更新完整参照。清单不携带正文、手机号、外部登录标识或密码摘要。即便清单校验成功，也不能推断快照之间未留痕的撤销或来源中不存在的事实。
