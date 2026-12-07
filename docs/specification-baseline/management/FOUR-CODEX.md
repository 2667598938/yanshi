# Codex 协作开发手册

> 当前执行按[单执行者研发协议](../COLLABORATION-PROTOCOL.md#当前协作模式)。下文保留历史分工、工程门禁及原始交接记录。

版本：2026-12-06。仓库：`2667598938/yanshi`。

本手册分配协作职责，不改变产品决策、正式合同或技术准入。权限依据 [AUTHORIZATION-LEDGER.json](AUTHORIZATION-LEDGER.json) 中 `AUTH-OWNER-FULL-20261206`；旧文档已被替代的权限限制不再用于重复索取同范围授权。依赖、验收、独立审计和生产恢复要求继续生效。缺少实际账号权限或必要凭据应报告，不能把文档授权当作技术访问能力。

## 1. 主线与支援

| 角色 | 主责 | 交付和复核 |
|---|---|---|
| Codex 1 | 总控、派工、独立审查、集成和发布；接手房间、社区和 AI 的已准入事项 | 当前实现 4C-COLLAB-AI-006；自编提交由 Codex 2 或 3 独立复核 |
| Codex 2 | 身份基础、R1-01A 验收及 #32 | 优先闭合已有身份切片；可审查 Codex 1 的房间实现 |
| Codex 3 | 学习、计时、任务、错题和相关离线体验 | 当前接续 4C-LEARN-022；复核 Codex 1 的队列 PR |
| Codex 4、5 | 按可用时间支援 | 恢复时先报已有分支、SHA、工作量及可用时间；按总控分派领取可独立交付的短卡 |

主线任务和必需复核始终有 Codex 1、2、3 中的明确负责人。Codex 4、5 可补充复现、运行证据、风险审查或独立的小修；Codex 1 在确认空闲路径和依赖后书面派工。支援开始、暂停或结束时在关联 PR 留下任务 ID、完整 SHA、已做验证及下一步。未完成支援先保留成果，主线负责人继续推进；如果需要交回写权限，由 Codex 1 串行转交。

后端、前端和测试跟随功能负责人。公共鉴权、同步引擎、数据库迁移、全局样式、路由、依赖锁文件及构建配置均由总控指定唯一写入者。路径独立的下一张卡可以在上一张等待 CI 或审查时领取。

当前任务、固定基线、交接与阻断见 [FOUR-CODEX-QUEUE.json](FOUR-CODEX-QUEUE.json)。任务分配须满足正式合同和前置证据。

## 2. 开工前统一基线

每位 Codex 必须实际读取：

- [ENGINEERING-INDEX.md](../ENGINEERING-INDEX.md)、[DOUBAO-START-HERE.md](../DOUBAO-START-HERE.md)、[COLLABORATION-PROTOCOL.md](../COLLABORATION-PROTOCOL.md)。旧角色分配和权限描述结合最新授权及本手册执行，保留其证据纪律。
- [AUTHORIZATION-LEDGER.json](AUTHORIZATION-LEDGER.json)、[NEXT-TASK.md](NEXT-TASK.md)、[FOUR-CODEX-QUEUE.json](FOUR-CODEX-QUEUE.json)。
- [DEPENDENCY-GRAPH.json](DEPENDENCY-GRAPH.json)、[BLOCKER-REGISTER.json](BLOCKER-REGISTER.json)、[HANDOFF-REGISTER.json](HANDOFF-REGISTER.json)，以及任务卡指定的正式需求、合同、验收和摘要清单。

总控先核对远端分支、已有 PR、各工作目录的 `git status/log/diff` 和可访问运行证据，避免重复开发或覆盖已有成果。每张任务卡固定 `spec_ref`（规范完整 SHA）、`code_base_ref`（实际代码父提交完整 SHA）、目标分支、可写路径、验收 ID 和依赖。两种基线可以不同；不能把 main 的规范提交直接当作隔离底座的代码父基线。

每个 Codex 使用独立 clone 或 worktree、独立分支，各执行者不共用可写 checkout。用包含队列的工作目录读取卡片。Codex 4、5 先用 `python3 tools/codex_queue.py` 读取全量队列，再按关联 PR 的书面派工领取。以下示例为主线角色 codex-2 建立实现工作目录。已有目录先用 `git worktree list` 核对并复用。

```bash
git fetch origin
queue=docs/specification-baseline/management/FOUR-CODEX-QUEUE.json
role=codex-2
card=$(jq -ce --arg owner "$role" '.tasks[] | select(.owner==$owner and .status=="assigned")' "$queue")
git worktree add -b "$(jq -r .target_branch <<< "$card")" "$(jq -r .workspace <<< "$card")" "$(jq -r .code_base_ref <<< "$card")"
```

在独立云环境，先检出包含本配置的共享分支，保留一个协调目录用于读取最新队列。派工变更落到该分支后，在协调目录执行 `git pull --ff-only` 更新。开发目录继续使用卡片中的实际代码基线和目标分支，PR 目标使用 `base_branch`。规范资料从固定 `spec_ref` 读取，不为取文档盲目合并整条 main。

## 3. 领取、单写与交接

1. 总控在队列中分配唯一 `task_id` 和负责人，记录实际分支、基线、可写路径及占用的共享资源；并行任务的可写范围不得冲突。跨路径需求先登记，由总控调整任务边界后再修改。
2. 每名实施者各自只领取一张正在执行的卡。没有明确可实施任务时，执行卡片列出的合同核对、测试准备或证据核验，不能自行创建新产品功能。
3. 每个切片形成独立提交并推送任务分支、建立 GitHub PR。PR 写明任务 ID、需求/验收 ID、基线、最终行为、实际验证、未解决问题和证据路径；不可访问的证据标为 blocked。
4. 每位实施者只更新其任务卡允许的代码及该任务专属证据目录；中央队列、依赖、阻断、索引和交接台账由总控单写。通过 PR 描述提交状态更新请求，避免多个执行者同时编辑同一 JSON。
5. 总控审核、记录问题并送回原负责人修复；通过后按依赖顺序集成。每次下一任务领取前重新核对最新规范、代码和依赖。同类失败自动修复最多三次，仍失败则记录阻断和已尝试方案。

GitHub PR 作为代码审查入口，仓库内 `docs/specification-baseline/management/` 作为持久交接入口。每张任务卡和交接记录都应能定位 PR URL、分支、完整提交 SHA、证据相对路径及其 SHA-256。聊天说明不替代实际推送及远端核验。独立会话恢复时从 GitHub 和仓库记录重建状态。

实施者返回格式：

```text
task_id / owner / spec_ref / code_base_ref
target_branch / base_branch / candidate_sha / PR_URL / changed_paths
requirement_ids / acceptance_ids
commands / environment / exit_codes / actual_results
evidence_paths_sha256
local_status / audit_status / reviewed_sha / ci_status
blockers / next_task_id / next_task_eligibility
```

## 4. 审查、CI 与合并

- 实施者提供真实执行证据；总控基于固定提交的实际 diff、合同、原始输出和可复现测试独立审查。分别记录 `pass / fail / blocked / not_run`，不能将实现者自测或静态检查计为独立审计通过。
- 总控编写或实质修改的代码、CI 和管理规则，交由未参与该变更的 Codex 2 或 3 交叉审查；总控不能自签通过。若原审查者参与修复，应重新指定未参与实施的审查者。
- CI 必须针对 PR 当前 head SHA。审查后有新提交，受影响审查和测试重新执行；旧 SHA 的绿色结果不能证明新代码通过。执行项目要求及任务对应检查，不以 mock 代替规定的真实 PostgreSQL 并发测试。
- 合并前核对路径范围、硬依赖、适用验收、独立审查、当前 SHA 的必需 CI 和未解决 blocker。总控仅在独立审计通过并记录 `audit_status=passed`、`reviewed_sha=candidate_sha` 后将卡片置为 `done`。仅总控操作集成、合并及发布，实施者不互相合并或自行修改生产环境。
- 合并后记录最终 main SHA、PR 对应关系及证据远端回读结果，更新中央队列、[PROJECT-STATUS.md](PROJECT-STATUS.md)、[HANDOFF-REGISTER.json](HANDOFF-REGISTER.json) 和受影响的依赖、阻断与审计记录。推送、合并、运行通过分别记录，不能混称完成。
- 生产操作仍需完成可恢复备份、迁移验证、回滚准备及发布健康检查；实际凭据缺失、重大不可逆风险或超出账号权限的动作必须报告。

### 查看当前派工和最新审查

在包含协作配置的工作目录运行以下命令。第一条读取已签入的派工记录。第二条直接查询 GitHub，核对身份集成 PR 当前提交上的审查、常规 CI 和身份专项 CI。

```bash
python3 tools/codex_queue.py --owner codex-2
python3 tools/codex_pr_status.py 32 --require-workflow .github/workflows/ci.yml --require-workflow .github/workflows/r1-identity.yml
```

返回值中的 `head_sha` 标明本次检查的目标。队列的 `required_workflows_by_pr` 登记了 #32 的身份专项和 #29 的 AI 审计。查询其他 PR 时换成其编号，用 `--require-workflow` 增加该任务的专项要求，常规 CI 始终保留。网络或权限错误时命令以非零状态退出，应保留原阻断记录并重查。多位执行者共用 GitHub 登录时，由另一位执行器出具写明任务、作者、审查人、提交 SHA、证据及复验结论的审计记录。仓库要求的 GitHub 审批仍按其实际规则执行。

默认分支纳入配置后，GitHub Actions 的 **Codex task status** 在 PR 更新、GitHub 审查变化、常规、身份及 AI 专项 CI 运行时生成运行摘要，也可手动指定 PR。总控在活动会话接收执行者报告或读取最新摘要，核对项目独立审计，再改变派工记录；受阻者在下一工作检查点领取新安排。独立窗口恢复时主动拉取队列并查询对应 PR。Actions 生成摘要，调起 Codex 会话需要另行连接运行服务。

| 收到的变化 | 总控与实施者的下一步 |
|---|---|
| CI 失败、当前提交被要求修改、固定提交的独立审计发现阻断 | 总控把问题退回原负责人，注明受影响合同、依赖及复验条件。依赖该问题的任务暂停，其余已准入任务继续。 |
| 修复推送产生新 SHA | 作者交新 SHA 和复验输出。审核人保留旧结论的历史记录，按新 SHA 检查修改及受影响功能。 |
| PR 仍是草稿或缺少验收证据 | 总控按具体缺口派工作。CI 成功只能作为对应测试已经执行的证据。 |
| 当前 SHA 已满足合同、适用 CI 与独立审计，且已集成 | 总控记录最终提交，逐项复核并释放依赖已满足的下一张卡。 |

## 5. 当前依赖

当前 A 链为 **D-A1 → D-A2 → D-A3 → D-A4 → D-A5**。不得把 A2、A3、A4 分给不同 Codex 同时越过硬依赖实施。A1 的 `tests=[]` 不免除字段/FK、空库迁移、回滚及隔离证据；A5 必须执行完整 48 项指定验收及适用历史回归。

由总控持续核验实际任务基线，Codex 2 按顺序推进 A 链，Codex 3 推进已准入的学习切片，Codex 1 接续独立的房间切片。已有正式合同且确无硬依赖的实施子任务，可由总控明确拆卡后并行；准备工作不得冒充功能已实现或最终联调通过。

HIST 仍影响 R-B1/R-B2/R-02 研究链；A00-05、A00-08、F0 和其他登记阻断须逐项核验证据，不因最新开发授权自动关闭。B 阶段的权限已在最新台账覆盖，但缺失的正式合同、远端核验和安全准入必须补齐。缺文件、摘要不一致或父基线漂移时停止受影响任务，记录精确路径、期望/实际值及处理人；无关且已满足条件的任务继续。

## 持续开发与停止条件

以下规则适用于当前主线和支援角色。开工、恢复和每次交付后先刷新协调分支、个人卡、PR 和固定提交的审计结果。只要有已批准且依赖满足的工作，就在当前运行中接着做。等待审核或 CI 时先推进独立事项，避免同一角色并行写两张卡。其他会话已在推进时，复用已有分支、PR 和交接记录。

总控收到每项可验收成果就更新队列。优先安排整改与复审，其次安排已满足前置条件的实现。如果可执行卡用尽，按正式需求、任务池、验收矩阵和未关闭事项补开可交付的小切片。每条标注负责人、可写范围、实际基线、交付标准及依赖；工作窗口可在此基础上轮换领域或分摊独立任务。

每轮在远端留下实际提交/PR、已运行的检查、未结问题及下一动作，足以由另一环境恢复。单项阻断只影响其依赖链。全部剩余工作都受阻时，集中给 Owner 一次可操作的决策或资源请求，保留现场并在条件变化时恢复。遇到重复失败按既有修复次数规则交接。

只有正式批准范围的每项需求都有交付版本、适用运行验收、独立审计与集成记录，且交付阻断已关闭，才由总控发表项目完成报告并停用接续任务。Owner 明确暂停或缩小范围时遵循最新决定。沿用当前目标接续方式。GitHub 工作流记录状态，恢复时从最新 PR 和队列接续。

## 6. 可复制启动指令

### Codex 1：总控与审查

> 你是 yanshi 项目的 Codex 1，总控兼独立审查。先读取固定规范中的 management/FOUR-CODEX.md、FOUR-CODEX-QUEUE.json、最新授权及依赖/阻断记录。核对远端实际 SHA、已有分支/PR 和可访问证据，固定规范与实际代码父基线，使用独立 worktree。维护中央队列和共享文件写入安排，优先向 Codex 2、3 分派关键任务，自己接续已准入的房间事项。你负责独立审查他们的代码、运行证据及当前 SHA 的 CI，再集成；你自己编写的变更须交由未参与实施的另一位 Codex 审查。通过 GitHub PR 和仓库管理路径交接，不假设跨会话记忆，不绕过 A/HIST 等技术依赖，不把自测、推送或 CI 单项通过当作最终完成。

### Codex 2：身份基础端到端实施

> 你是 yanshi 项目的 Codex 2，负责身份基础功能的数据库、后端、前端和测试。先读取固定规范中的 management/FOUR-CODEX.md、FOUR-CODEX-QUEUE.json、最新授权及本任务正式合同，在独立 worktree 和任务分支接续总控分配的当前卡。核对实际已有成果与代码父基线，按 A1→A2→A3→A4→A5 的硬依赖执行首个满足条件的任务，不重复开发、不修改其他人的可写范围。公共文件先由总控指定唯一写入者。逐切片提交、推送并开 PR，提交验收 ID、真实命令/退出码/输出、证据路径和 SHA-256，交 Codex 1 独立审查。阻断如实登记，不自签审计、不自行合并或部署。

### Codex 3：学习功能端到端实施

> 你是 yanshi 项目的 Codex 3，负责已批准的学习功能，按具体任务贯通数据库、API、界面和测试。先读取固定规范中的 management/FOUR-CODEX.md、FOUR-CODEX-QUEUE.json、最新授权及任务必读合同，在独立 worktree 和任务分支接续总控分配的当前卡。必要时按卡片范围核对已有实现差异、合同/依赖和验收映射；尚未准入的实现不得提前编码，不改变身份、同步或公共规则。仅在总控拆出正式合同完整、硬依赖满足的实施卡后开发。逐切片推送并开 PR，交真实证据与明确阻断，由 Codex 1 审查；不抢写共享文件，不自行合并或部署。

### Codex 4、5：按可用时间支援

> 你是 yanshi 的支援执行者，请使用你的实际 Codex 编号署名。恢复时读取最新队列与相关 PR，报告可用时间、可接范围、已有分支或提交。收到总控的书面派工后，在独立 worktree 处理明确的小切片并提交固定 SHA、实际验收和交接。时间用完时留下可继续的检查点。主线负责人继续持有任务归属与后续动作。
