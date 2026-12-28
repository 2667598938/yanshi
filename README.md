# 研时 Yanshi

考研学习工具。用清单安排今天的任务，专注后复盘，在错题本里按计划复习。学习记录优先写入浏览器本地数据库，联网后同步。另有自习室、院校、资料、社区、AI 助教和管理后台。

[当前研发状态](docs/specification-baseline/management/PROJECT-STATUS.md) · [当前任务](docs/specification-baseline/management/NEXT-TASK.md) · [产品规则](docs/product/rules.md) · [发布核对](docs/development/release-phase-one.md)

学习记录的本地保存和云端同步分别核验。隔离身份验收、模拟支付或容器冒烟均不代表主站已放行。

## 本地运行

使用 Python 3.12 和 Node.js 22.12 以上的 22 系列版本。从仓库根目录启动两个终端。首次运行使用开发库，已有环境先核对 `DATABASE_URL`，避免连接到生产库。

```bash
cd server
python3 -m venv .venv
. .venv/bin/activate
python -m pip install --require-hashes -r requirements.lock
cp -n .env.example .env
python -m alembic upgrade head
python -m app.seed
python -m uvicorn app.main:app --reload --host 127.0.0.1 --port 8000
```

```bash
cd web
npm ci
npm run dev
```

打开 [学习端](http://localhost:27341) 或 [API 文档](http://127.0.0.1:8000/docs)。管理员首次初始化、Windows 命令及环境变量见[本地环境](docs/development/local.md)。

## 从哪里开始

| 工作 | 入口 |
| --- | --- |
| 修改页面、接口或同步逻辑 | [模块地图](docs/development/modules.md) · [前端](web/README.md) · [后端](server/README.md) |
| 了解产品和验收范围 | [文档导航](docs/README.md) · [产品状态](docs/product/status.md) · [验收清单](docs/qa/acceptance-checklist.md) |
| 运行测试和提交修改 | [贡献指南](CONTRIBUTING.md) · [自动化协作](AGENTS.md) · [安全报告](SECURITY.md) |
| 部署、备份与恢复 | [运行手册](docs/operations/README.md) · [阿里云](deploy/aliyun/README.md) · [Azure](deploy/azure/README.md) |
| 查阅旧设计、报告和证据 | [历史索引](docs/history/README.md) |

真实收款、第三方登录和 LiveKit 等外部能力需单独配置、联调与验收。正式使用前请核对备份恢复及业务合规条件。请勿提交密钥、数据库和用户附件。

前端生产依赖及版本见[第三方声明](web/public/THIRD_PARTY_NOTICES.txt)，许可与版权原文见[许可全文](web/public/THIRD_PARTY_LICENSES.txt)。两份文件可在「关于研时」下载。服务端依赖以[锁文件](server/requirements.lock)为准，PyMuPDF 的许可依据见[开源组件核对](docs/development/open-source-reuse.md)。

[专有软件，保留所有权利](LICENSE)
