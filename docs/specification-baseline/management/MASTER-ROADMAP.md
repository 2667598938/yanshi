# C2 双轨路线图

> 2026-12-05实施计划更新：Owner要求以最新main原项目持续增量整改；历史重建/研究池保留为来源，不代表真实实现进度。[当前计划与冲突登记](../../incremental-remediation/README.md)优先适用于现有业务改造，五批范围不删除。

Owner 已批准 Q1–Q6（2026-12-02）。研究按 R-HIST → R-B1 → R-B2 → R-02，不等待 A 全部开发；历史归档闸门仍生效。开发按既有 A1–A5 本地隔离授权和实际依赖进行，不得自动开启 B。审计按 V-A1–V-A5 独立送审；阻断只影响依赖链。代码推送、合并、部署仍分别授权。

四个任务池：[研究](RESEARCH-BACKLOG.json)、[待开发](READY-BACKLOG.json)、[实施](DEVELOPMENT-BACKLOG.json)、[审计](AUDIT-BACKLOG.json)。[状态](PROJECT-STATUS.md)、[依赖](DEPENDENCY-GRAPH.json)、[授权](AUTHORIZATION-LEDGER.json)、[阻断](BLOCKER-REGISTER.json)、[交接](HANDOFF-REGISTER.json)、[Issues](ISSUE-REGISTER.json)。

[下一任务领取合同](NEXT-TASK.md)：每次开始、恢复与完成切片后按实际证据、权限和依赖重新领取。
