# Yanshi 研时｜统一工程规范总索引

版本：2026-12-02 审阅候选（未入库；不得直接视为现行授权）。仓库：2667598938/yanshi。与 StudyWeave 研序严格隔离。

## 1. 固定基线与权限
- 主规范：main @ `6bcca995ad06fbd6ce70957b9f18da62e758d63f`，`docs/specification-baseline/README.md`。
- 隔离底座：`rebuild/r1-00-foundation` @ `48944773788c6272a5b5b9af120f000d91b87b1f`；领先 main 8 提交。`rebuild/r1-00-foundation/evidence/closeout-review/final-bounded-admission.md` 是当前范围审计；A00-05 partial，A00-08 blocked，F0-A01–09仍阻断。真实CI成功不等于整体准入。
- 原 R1-01A 仅获用户本地隔离实施例外授权；无真实用户、邮件、生产、推送、部署授权。A实际实现未核验；B1/B2、R1-02仅研究准备。
- 优先级：明确批准且可追溯的决定/ADR > 当前领域规范及适用增量 > 派生合同/原型 > 实现。候选不可覆盖批准项。冲突登记，不自行选择。

## 2. 已存在的远端阅读入口（相对 main 固定提交）
| 层级 | 路径 | 状态 |
|---|---|---|
| 产品/领域 | `docs/specification-baseline/README.md`（指向 spec/00–61） | 154项产品决定；历史增量须看决策记录 |
| 决策 | `docs/specification-baseline/spec/16-decision-log.md` | 决策索引 |
| F0/F1 | `docs/specification-baseline/spec/62-f0-auth-evidence-contract.md`、`spec/63-f1-architecture-adr.md` 至 68 | 工程合同候选/阻断 |
| F2 | `docs/specification-baseline/spec/69-f2-erd-overview.md` 至 78 | 295候选实体，不能一次性建表 |
| F3 | `docs/specification-baseline/spec/79-f3-api-contract-overview.md`、`contracts/`、README 后续版本链接 | 接口及权限候选，保留未合并/禁用项 |
| v2.7.6/7 | `docs/specification-baseline/contracts/review-v2.7.6.manifest.json`、`review-v2.7.7.manifest.json` | 14/18原件记录，需完整字节复验 |
| v2.7.8–F4 | `docs/specification-baseline/review-archives/path-map-F4-04.json` | 237原始映射、235唯一目标，路径存在；12原ZIP摘要吻合 |
| F4 | `docs/specification-baseline/prototype/f4-04-linked-preview.html`、`spec/186-f4-04-f5-handoff.md` | 原型非产品实现 |
| F5 | `docs/specification-baseline/spec/187-f5-unified-acceptance-matrix.md`、`spec/188-f5-engineering-invariant-specs.md`、`spec/189-f5-slice-admission.md`、`spec/190-f5-implementation-and-migration-plan.md`、`spec/191-f5-f4-remediation.md`、`spec/192-f5-release-gates-and-review.md` | 555验收、114不变量、20切片、39启用边界、24整改、11类阻断 |
| F5证据 | `docs/specification-baseline/review-archives/F5/path-map.json`、`contracts/f5-atomic-acceptance-matrix.candidate.json` | 37原件映射；源ZIP摘要吻合 |

未标注全路径的同一表格条目相对于 `docs/specification-baseline/`。所有现行入口在入库后必须由实际链接检查确认，不凭文件名推定。

## 3. 待入库候选目标（尚不存在，不得作为可用链接）
- `docs/specification-baseline/review-archives/R1-01A-admission/`：17个原始成员，候选合同与已批准参数、48项运行验收初始not_run。
- `docs/specification-baseline/review-archives/R1-01A-handoff/`：10成员（含嵌套A原ZIP）；原文、字段合同、开发清单，不自动冻结新增物理字段。
- `docs/specification-baseline/review-archives/R1-01B/`：16成员（含嵌套A交接ZIP）；B候选与R1-02准备，不实施。
- `rebuild/r1-00-foundation/evidence/ci-archive/46814131987/original.zip`：7成员，原制品SHA256 `1fdb0ebb4d1ba5cd22d409cb45093570f503eac4c6b7b7415294c08c2987fc86`，仅隔离分支。
- `yanshi-R1-00-ci-evidence.zip`：4成员，先与3个已入库历史CI制品比对，避免误认最新制品或重复上传。
- 25份旧设计包和2份字节相同的旧源码快照：历史区，先安全扫描/跨项目检查/远端去重，未批准不得上传；不得覆盖现行规范。
- 建议将本文件、`DOUBAO-START-HERE.md`、`inventory.json`、逐件清单归档至 `docs/specification-baseline/`，根README仅追加新入口（待批准）。建议历史档案分目录/分支，保留原件、摘要、版本、取代关系，不使用同名覆盖。

## 4. 验收与每轮固定交付
研究原件 → 原始ZIP及成员hash → 版本/决定/需求/状态映射 → 安全与跨项目检查 → Owner单独授权（仓库、分支、文件清单、是否合并）→ 远端提交 → 固定SHA逐路径/逐原件摘要/链接核验 → 更新总索引、开发入口、交接包及阻断表 → 仅开启明确授权的下一轮。
核验失败禁止把阶段标记为已入库或开启依赖任务；保留原始失败证据。不得将技术候选、静态检查、原型或真实CI通过混淆为正式业务验收。

## 5. 本轮审计局限
文件库按项目名及相关明确前缀清点；未覆盖豆包本地目录、无法匹配的匿名文件或其他存储。49 ZIP（48库内+1 Actions），3006成员出现位置、1647不同摘要；96独立文件中78与ZIP成员字节相同、18无匹配。完整逐件清单见同目录CSV/JSON。已证明13个源ZIP与远端映射记录摘要一致、274条路径映射均命中远端提交差异，未逐个下载全部远端blob核验。历史25份及旧源码快照不能标成未入库，仅待核查。当前无GitHub写入。
