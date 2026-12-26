# 豆包下一任务领取合同（C2）

## 当前任务

仓库整理已提交 [PR #244](https://github.com/2667598938/yanshi/pull/244)，分支为 `refactor/yanshi-modules-20261226`。实现与文档检查点为 `222103aed141a8219c59ffd1397469fd6b311e3a`。本次登记之后，以 PR 最新提交核对 CI、权限、回退和独立审查。

[中央队列](FOUR-CODEX-QUEUE.json)与[交接台账](HANDOFF-REGISTER.json)记录当前范围。Pillow 依赖审计尚未通过，合并及发布保持待定。历史领取顺序不用于派发新任务。#27 的独立审计与本次自测分别记录。

## 历史领取顺序（2026-12-08 对账）

2026-12-08 对账结果：R1-01A 身份集成分支的 PR #32 已于 2026-12-08 合入 main（批次 PR #174），开发侧 D-A1–D-A5 的 Issue #22–#26 已关闭；当前没有已授权且无阻断的实施切片可直接领取。

剩余事项按性质区分：

1. **独立审计**：Issue #27 `[V-A] R1-01A 逐切片独立审计` 仍开放，V-A1–V-A5 保持 `awaiting_evidence`。单执行者自查不能替代独立审计。
2. **研究闸门**：Issue #18 HIST、#19 R-B1、#20 R-B2、#21 R-02 仍开放，缺 Owner 实施授权与已入库的远端核验交接包。
3. **外部配置**：生产部署所需的 `DEPLOY_ENABLED`、Azure OIDC secrets 与服务器执行权限均未配置；完成代码与本地运行验收后仍不能宣称上线完成。

按[单执行者研发协议](../COLLABORATION-PROTOCOL.md#当前协作模式)及[授权台账](AUTHORIZATION-LEDGER.json)执行。每次开工核对远端与工作树；没有可领取的已授权切片时，返回 `NO_AUTHORIZED_TASK/BLOCKED` 并列明原因，只做整改、回归或证据整理，不制造新功能。

历史记录：优先接续 4C-ID-001 的 #32 替代候选及未闭合验收。并行角色和授权限制见下方历史记录，适用合同和技术依赖继续逐项核对。

## 历史 C2 领取方式

> **四个 Codex 领取任务时**，从[四人队列](FOUR-CODEX-QUEUE.json)读取总控已分配给自己的卡片，并按[协作手册](FOUR-CODEX.md)交接。以下 C2 规则用于核对既有任务及依赖，实施权限参照[最新授权](AUTHORIZATION-LEDGER.json)。

本文件落实已批准 C2 Q1–Q6，不授予新开发或远端写入权限。

每次开工、恢复、切片完成后，读取 main 最新 [开发入口](../DOUBAO-START-HERE.md)、[待开发任务池](READY-BACKLOG.json)、[实施池](DEVELOPMENT-BACKLOG.json)、[依赖](DEPENDENCY-GRAPH.json)、[授权](AUTHORIZATION-LEDGER.json)、[交接](HANDOFF-REGISTER.json)、[阻断](BLOCKER-REGISTER.json) 与 [审计池](AUDIT-BACKLOG.json)，固定实际 spec_ref，并单独报告本地代码父基线。

1. 对照本地 git status/log/diff、合成迁移与运行证据；只跳过已有真实通过证据的工作，不重复开发，不覆盖本地成果。
2. 按任务 ID 与依赖拓扑领取首个未完成、已授权、前置条件已满足的切片。A1→A2→A3→A4→A5。下一切片的硬依赖必须核验，不需等待无关切片的审计；依赖审计发现 blocker 时停止受影响链。候选、待审批、待证据的记录不能当作通过。
3. 每片完成后保留本地提交或 diff、命令/环境/退出码/真实输出、测试 ID、证据 SHA-256、失败与阻断；交 Owner 转给独立审计。禁止在没有代码推送授权时上传代码或自行更新 GitHub。无远端写权限时本地记录进度，不假设远端任务池已同步。
4. 再读最新任务池，比较规范变更；如影响已做工作，提交差异审计，不自行改变合同。若存在已授权且无阻断依赖的任务，继续执行。若没有，返回 NO_AUTHORIZED_TASK/BLOCKED 与原因；只做已授权的整改、合成回归或证据整理，不制造新功能。
5. A5 完成后，B1/B2/R1-02 必须分别具备 Owner 实施授权、已入库并远端核验的交接包、依赖及安全准入。研究完成或 Issue 已创建都不等于实施准入。研究方持续更新队列，Owner 不需复制全部规范。

返回格式：task_id, spec_ref, code_base_ref, local_commit/diff, test_results, evidence_paths_sha256, blockers, next_task_id, next_task_eligibility, next_task_reason。明确 pass/fail/blocked/not_run；独立审计由 ChatGPT 根据证据完成。两 AI 不具备默认直接通信或后台自动执行，须由 Owner 触发工作并交接尚未共享的证据。

## 已批准第二轮审计补充
A1 tests=[]不得视作验收通过，按原worklist提供字段差异、FK、真实隔离迁移及回滚证据；A5执行全48项。分别记录local_status和audit_status，不能自行签署独立审计；同类失败既有授权内最多3次自动修复，超过上限报告阻断。参见[原始持续开发交接](https://github.com/2667598938/yanshi/blob/89aee4c75d0fcfc61aec987359e27d28b3112d67/docs/specification-baseline/review-archives/R-HIST-round2/DOUBAO-CONTINUE.md)。原权限和依赖不变。
