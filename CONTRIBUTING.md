# 参与研时开发

使用[本地环境](docs/development/local.md)的 Python 3.12 虚拟环境和 Node 22.12+。从最新 `main` 建立短分支，提交说明标明范围、风险和验证。每次 PR 聚焦一个可验收的变更，保留现有评审历史。

## 提交前验证

在独立工作副本中运行，先激活后端虚拟环境，使用全新测试数据库。

```bash
python3 tools/codex_queue.py
python3 -m unittest discover -s tools -p 'test_codex_*.py'
(
  cd server
  python -m pip install --require-hashes -r requirements.lock
  export DATABASE_URL=sqlite:///./ci.sqlite
  python -m alembic heads
  python -m alembic upgrade head
  python -m alembic check
  python -m pytest -q
)
(
  cd web
  npm ci
  npm test
  npm run build
)
git diff --check
```

使用 Ruff 与 Prettier 检查格式。保留 `ruff format --check .`、`ruff check .` 和 `npm run format:check` 的结果，区分已有问题与本次变更。不要混入无关格式化。

- 新行为补测试，修复先写复现用例。涉及模型时追加迁移，保持单头，同时验证空库、旧库和备份恢复。按[迁移工作流](.github/workflows/postgres-migrations.yml)补测 PostgreSQL。
- 更新依赖时同步锁文件。按 [CI](.github/workflows/ci.yml) 检查依赖审计、镜像和隔离部署冒烟。
- 不提交私钥、环境文件、用户数据和生成物。不要强推已评审提交。合并前检查 CI、独立审查、变更范围与回退步骤，采用 merge commit 保留历史。
