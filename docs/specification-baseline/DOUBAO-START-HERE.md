# 豆包唯一开发入口｜Yanshi 研时

> 当前执行按[单执行者研发协议](COLLABORATION-PROTOCOL.md#当前协作模式)。下文保留历史分工、工程门禁及原始交接记录。

> **2026-12-06 四人开发入口。** 当前分工和派单见[协作手册](management/FOUR-CODEX.md)。下文记录原 C2 流程。实施与远端操作的权限按[C2.2 授权台账](management/AUTHORIZATION-LEDGER.json)执行，具体任务仍须核验正式合同、技术依赖和验收证据。

先读 [统一工程规范总索引](ENGINEERING-INDEX.md) 与 [当前入库状态](https://github.com/2667598938/yanshi/blob/89aee4c75d0fcfc61aec987359e27d28b3112d67/docs/specification-baseline/review-archives/unified-inventory-20261202/import-status.json)。同时阅读 [三方协作协议 C2](COLLABORATION-PROTOCOL.md)。本入口不是新实施授权。不要将旧版 README 的运行命令当作重建指令。

## 已归档原件（完整核验状态见入库记录）
- [A 准入包与原始 ZIP](review-archives/R1-01A-admission/)
- [A 开发交接包与原始 ZIP](review-archives/R1-01A-handoff/)
- [B 研究包与原始 ZIP](review-archives/R1-01B/)
- [R1-01A 原始开发指令](https://github.com/2667598938/yanshi/blob/89aee4c75d0fcfc61aec987359e27d28b3112d67/docs/specification-baseline/review-archives/R1-01A-handoff/DOUBAO-%E5%BC%80%E5%8F%91%E6%80%BB%E6%8C%87%E4%BB%A4.md)
- [B 研究候选](review-archives/R1-01A-handoff/contracts/R1-01B-research.candidate.json)
- [R1-02 原始准备](review-archives/R1-01A-handoff/contracts/R1-02-preparation.json)
- [R1-02 深化准备](review-archives/R1-01B/contracts/R1-02-preparation.refined.json)

## 严格闸门
完整 A admission、数据库字段合同、开发 worklist 与 B 包已提交且 46/46 main 原件 SHA-256 回读通过，隔离 CI 8/8 同样通过。旧历史归档仍待处置。开工前必须分别固定规范提交与实际代码父提交，并逐项核验必读文件。不得猜测、生成替代合同或开始依赖缺失文件的新任务。A1–A5 仅原授权的本地隔离范围；既有工作先报告真实父基线、diff、迁移影响、48项验收及运行证据。真实 PG 并发不得以 SQLite 模拟替代。A00-05/08 与 F0 阻断继续保留。B1/B2/R1-02 不实施；本次统一归档完整核验前不开始新的研究。不得改旧业务、接触生产数据、真实邮件或部署。后续每轮按总索引的交付纪律执行，开发代理不自动获得 GitHub 写权限。

## C2 任务领取
先读 [研发管理入口](management/MASTER-ROADMAP.md) 和 [开发任务池](management/DEVELOPMENT-BACKLOG.json)。按实际依赖及既有授权执行 A1–A5，逐切片交证据，勿等待整个阶段结束；研究与实施不互相阻塞无依赖的任务。Issue 不授予新权限。

## 下一任务自动领取（按授权和依赖）
[下一任务领取合同](management/NEXT-TASK.md)：每次开工、恢复或完成切片后重新读取任务池；只领取已授权且依赖满足的任务。A5 后未获 B 实施授权即停在边界。

## R-HIST 第二轮交接（Owner 已批准，不新增权限）
[原始持续开发交接](https://github.com/2667598938/yanshi/blob/89aee4c75d0fcfc61aec987359e27d28b3112d67/docs/specification-baseline/review-archives/R-HIST-round2/DOUBAO-CONTINUE.md) 和 [独立审计](https://github.com/2667598938/yanshi/blob/89aee4c75d0fcfc61aec987359e27d28b3112d67/docs/specification-baseline/review-archives/R-HIST-round2/INDEPENDENT-AUDIT.md)。A1 tests=[]不是免验：必交字段差异、FK、空库真实迁移/回滚及隔离证据；A2–A5按原测试合同，A5全48项。区分本地测试与独立审计；同类失败在既有授权内最多3次自动修复，超过上限报告阻断。继续首个已授权且硬依赖满足的A任务，不等待无关审计；禁止B阶段实施、自动远端写入、合并及部署。HIST仍未关闭，不影响既有A本地隔离例外。
