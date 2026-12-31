# R1-01A 隔离身份文件去向

[文档地图](../../../DOCUMENT-MAP.md) · [逐文件清单与 SHA-256](../../../DOCUMENT-INVENTORY.csv) · [集成边界](../../../../rebuild/r1-01a/INTEGRATION.md)

按 [ea479633 的 39 份原件](https://github.com/2667598938/yanshi/tree/ea47963322f49e3c3cf307558d047ae731fc024e/rebuild/r1-01a) 核对。37 份保留在 [rebuild/r1-01a](../../../../rebuild/r1-01a/)，两份旧提案迁到本目录。原位的两份 `.ARCHIVED.md` 只负责指路，不计入原件数。

## 002 提案已归档，请勿执行

[待裁定说明](review-pending/README.md)与[提案 SQL](review-pending/002-refresh-csrf.proposed.sql)保留当时的审批语境。全仓按路径和文件名查找，只有地图、审计、清单及提案内部引用。核对工作流、测试收集及迁移器拼接的文件名后，未发现执行入口。两份原件均未改写。

实际采用的是 [002 升级](../../../../rebuild/r1-01a/migrations/002.up.sql)与[回滚](../../../../rebuild/r1-01a/migrations/002.down.sql)。按[认证交付边界](../../../../rebuild/r1-01a/BLOCKERS.md)，只适用于专用合成库，升级时在排他锁下检查凭据表为空。重放与并发验证见 [T37–T39](../../../../rebuild/r1-01a/tests/test_refresh_lineage.py)。

## 保留原路径的依据

以下路径均相对于 `rebuild/r1-01a/`。文件按主要用途只计一次。

| 文件 | 份数 | 使用者 |
|---|---:|---|
| [BLOCKERS.md](../../../../rebuild/r1-01a/BLOCKERS.md)、[INTEGRATION.md](../../../../rebuild/r1-01a/INTEGRATION.md) | 2 | [交接清单](../../../specification-baseline/management/FOUR-CODEX-QUEUE.json#L258-L268)按路径记录。前者说明 002 的适用条件，后者区分隔离服务和主应用 |
| [requirements.txt](../../../../rebuild/r1-01a/requirements.txt) | 1 | [身份 CI](../../../../.github/workflows/r1-identity.yml#L25)和容量工作流均按原路径安装依赖 |
| [backend/](../../../../rebuild/r1-01a/backend/) 下的 api、challenges、database、registration、security、sessions | 6 | 测试和服务模块相互引用。[HTTP 工厂](../../../../rebuild/r1-01a/backend/api.py#L18)还直接读取[归档中的十操作合同](../../../specification-baseline/review-archives/R1-01A-admission/contracts/ten-operation-contracts.candidate.json) |
| [tools/migrate.py](../../../../rebuild/r1-01a/tools/migrate.py#L17-L28) 与 [migrations/](../../../../rebuild/r1-01a/migrations/) 的 001、002 双向 SQL | 5 | [身份 CI](../../../../.github/workflows/r1-identity.yml#L44-L63)执行升级、回滚、再升级。迁移器按版本与方向生成文件名 |
| [tests/](../../../../rebuild/r1-01a/tests/) 下的 `test_*.py` | 15 | [pytest 按目录收集](../../../../.github/workflows/r1-identity.yml#L47)，不需要工作流逐个点名 |
| [tools/public_junit.py](../../../../rebuild/r1-01a/tools/public_junit.py) | 1 | [生成可公开的 JUnit 报告](../../../../.github/workflows/r1-identity.yml#L51) |
| [tools/a5_proxy_preview.sh](../../../../rebuild/r1-01a/tools/a5_proxy_preview.sh#L6)、[浏览器脚本](../../../../rebuild/r1-01a/tests/browser_session_check.py#L1319)、[代理配置](../../../../rebuild/r1-01a/tests/fixtures/a5-entry-proxy.nginx.conf) | 3 | [手动选择 A5 预览](../../../../.github/workflows/r1-identity.yml#L65-L91)后，脚本指定浏览器文件，后者相对自身定位夹具 |
| [tests/run_identity_capacity.sh](../../../../rebuild/r1-01a/tests/run_identity_capacity.sh#L41-L48)、[容量探针](../../../../rebuild/r1-01a/tests/identity_capacity_probe.py) | 2 | [限定分支和草稿的容量工作流](../../../../.github/workflows/r1-identity-capacity-evidence.yml#L1-L44)调用脚本，复用十操作合同和三份测试辅助代码。常规 PR 通过不能证明容量达标 |
| [tests/ownership.sql](../../../../rebuild/r1-01a/tests/ownership.sql)、[tests/provider-ownership.sql](../../../../rebuild/r1-01a/tests/provider-ownership.sql) | 2 | [手工验收命令](../../../four-codex/codex-2/4C-ID-001.md#L27)用两个 `psql -f` 参数验证归属与唯一性，保留复现路径 |

## 如何回查旧入口

- R1-00 的 `rebuild/r1-00-foundation` 是隔离分支。按[工程索引](../../../specification-baseline/ENGINEERING-INDEX.md#L13-L17)中的固定提交查看审计与 CI 原件。
- R1-01A 的[正式入口准入记录](../../../specification-baseline/review-archives/R1-01A-admission/evidence/a5-formal-entry-admission.md)与[逐项覆盖表](../../../specification-baseline/review-archives/R1-01A-admission/evidence/a5-runtime-crosswalk.json)用于追溯 [#27](https://github.com/2667598938/yanshi/issues/27)。归档、隔离 CI 和正式产品验收分别取证。
