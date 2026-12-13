# 开发与提交

## 开工

1. 阅读[开发入口](AGENTS.md)、[当前优先级](docs/development/next.md)和[模块地图](docs/development/modules.md)。核对任务范围、前置条件和现有 PR。
2. 查看 `git status --short --branch` 与 `git worktree list`。如有未交接的同范围修改，保留现场，核清归属。
3. 执行 `git fetch origin`，从 `origin/main` 创建本次分支。在 PR 中记录规范提交、代码父提交、候选提交和验证环境。

```bash
git switch -c fix/short-description origin/main
git rev-parse HEAD
```

按内容使用 `feat/`、`fix/`、`chore/`、`docs/` 或 `test/`。一个 PR 解决一个问题，目标为 `main`。按[积压 PR 处理决策](docs/adr/0001-backlog-merge-policy.md)核对曾经的堆叠分支。保留已评审提交和独立成果，禁止通过强推覆盖。

## 改动与验证

[环境与启动说明](docs/development/local.md)给出锁定依赖的安装方式。以下命令分别在表内目录运行。

| 目录 | 命令 | 检查内容 |
| --- | --- | --- |
| 根目录 | `python tools/codex_queue.py --owner codex-current` | 当前串行任务与依赖 |
| 根目录 | `python tools/check_docs.py` | 本地文件、章节、源码行号、分组索引、CSV 入口与归档链接对照 |
| 根目录 | `python tools/check_pinned_links.py` | [检查固定提交链接](docs/development/verify-inventory.md#检查固定提交链接)，需要本地历史对象，可附 PR 说明 |
| 根目录 | `python tools/check_handoff.py HEAD` | 在 #235 整理分支[逐提交复核交接摘要](docs/development/verify-inventory.md#按提交复核整理交接)，需保留原始提交历史 |
| 根目录 | `python tools/check_inventory.py refs` | 比较远端分支与清单，另可[核对开放 PR](docs/development/verify-inventory.md#当前分支和开放-pr) |
| 根目录 | `python tools/check_inventory.py paths` | 从历史 Git 对象复核文件清单和 #236 的冲突标记，需相关提交历史 |
| 根目录 | `python tools/check_dependency_audit.py HEAD` | 离线对照依赖声明和锁文件，可另传[前端作业日志](docs/development/dependency-audit-2026-12-13.md#比较新候选) |
| 根目录 | `python tools/check_integration.py HEAD origin/main` | 试合两个本地提交，检查冲突、文档及迁移头。跨分支对照时替换第二个提交，见[复查说明](docs/development/recovery-2026-12-12.md#复查任意两个提交) |
| 根目录 | `python tools/check_integration.py --compare-docs HEAD origin/review/yanshi-mobile-fit-20261212` | 唯一冲突为 Markdown 时[比较两版链接](docs/development/readme-conflict-2026-12-13.md)，保留冲突状态 |
| 根目录 | `python tools/check_integration.py --migrations-only HEAD` | 只读迁移脚本，不执行应用或连接数据库。可追加多个提交，见[三分支示例](docs/development/recovery-2026-12-12.md#一次检查多条迁移线) |
| 根目录 | `python -m unittest discover -s tools -p "test_*.py"` | 仓库工具测试，含分支、PR 文件与冲突统计的一致性 |
| `server/` | `python -m alembic upgrade head`，再运行 `python -m alembic check` | 仅在独立测试库验证迁移与模型一致性 |
| `server/` | `python -m pytest -q` | 后端测试 |
| `web/` | `npm test`，再运行 `npm run build` | Node 测试、Vitest 和生产构建 |
| 根目录 | `git diff --cached --check` | 暂存区空白和冲突标记 |

改动模型时附迁移，验证旧库升级与回退。修复问题时先补复现用例，新增行为附正常与异常路径。格式检查沿用后端 `ruff format --check .`、`ruff check .` 与前端 `npm run format:check`。避免与目标无关的全仓格式化。实际 CI 范围见[工作流](.github/workflows/ci.yml)。

新建文档按[目录说明](docs/README.md)归类，并先暂存新增和改名文件。检查器按 Git 路径区分大小写，统计包括同页跳转的本地行内链接，忽略行内代码和围栏代码块。检查范围包括以 `#` 开头的 Markdown 标题、重复标题的数字后缀、显式链接锚点和 `#L6`、`#L6-L12` 等行号。双分支试合时检查合成树里的内容。

检查器不会请求外站。行号在文件范围内仍可能指向其他代码。引用特定版本时，使用完整提交号和对应代码范围，核对函数名。原件摘要和存档材料保持原样，修正入口可参照[错题与同步代码对照](docs/history/learning-sync.md)。

处理旧分支时先看[开发导航](docs/development/README.md)。按日期保存的清单用于回溯当时的主线和候选，后续合并前再取真实提交和共同祖先。多条数据库迁移即使文件名不同，也要在同一候选上核对 `python -m alembic heads` 与升级目标。

## 交付

- 提交信息使用 `type(scope): 简述`。确认差异中没有密钥、数据库、个人导出和构建产物。
- PR 说明动机、影响范围、验证命令与结果、尚未验证的部分和回退办法。前端改动附桌面与手机证据。
- 在[交接记录](docs/specification-baseline/management/HANDOFF-REGISTER.json)留下恢复入口。独立审查绑定实际候选 SHA，代码变化后再核对结论。
- 按原合并要求检查 CI 和审查，保留提交历史。部署和生产数据操作独立执行。
