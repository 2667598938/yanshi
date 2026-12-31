# 参与研时开发

## 环境

- 后端：Python 3.12，`cd server && python3 -m venv .venv && . .venv/bin/activate && pip install -e ".[dev]"`
- 前端：Node 20+，`cd web && npm ci`
- 数据库：默认 SQLite；迁移用 `alembic upgrade head`

## 提交前必须通过

```bash
cd server && ruff format --check . && ruff check . && python3 -m pytest -q
cd web && npm run format:check && npm run build && npx vitest run
```

改到模型层必须同时给出迁移，并确认 `alembic upgrade head && alembic check` 无新迁移。

## 分支与提交

- 按[四通道协议](docs/specification-baseline/COLLABORATION-PROTOCOL.md)从最新 `origin/main` 建 `platform/`、`backend/`、`web/` 或 `docs/` 任务分支，PR 目标为 `main`。
- 提交信息：`type(scope): 说明`，type 取 feat/fix/chore/docs/test/refactor
- 一个 PR 只做一件事；不要混入格式化全仓或无关重命名

## PR 要求

1. 描述里写清动机、改动面、验证命令与结果
2. 新增行为必须有测试；修 bug 先补能复现的测试
3. 不提交密钥、`.env`、数据库文件与构建产物
4. 有冲突时在分支上合并 `main` 解决，不 force-push 已评审的提交
5. 合并前 CI 必须全绿；合并方式统一用 merge commit，保留分支历史
