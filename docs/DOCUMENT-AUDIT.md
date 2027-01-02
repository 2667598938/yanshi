# 研时文档与档案审计

[文档地图](DOCUMENT-MAP.md) · [逐文件清单](DOCUMENT-INVENTORY.csv) · [基线 df91dd29a82f6e9a693cf354da4b42d29ebd9526](https://github.com/2667598938/yanshi/tree/df91dd29a82f6e9a693cf354da4b42d29ebd9526)

**首批归档 64 个文件，原件合计 6,845,790 字节，仓库实际释放 0 字节。** 22 组相同内容中有固定摘要、测试、原始交接和审计依赖，未删除任何副本。当前最容易误读的三处是身份准入 18/18、旧候选 CI 和发布清单的覆盖数。

## R1-01A 归档增补

以 [ea479633](https://github.com/2667598938/yanshi/tree/ea47963322f49e3c3cf307558d047ae731fc024e) 为准，[39 份原件](archive/rebuild/r1-01a/README.md)中 37 份仍有使用者。K8 的两份提案共 1,444 字节，原样迁入归档，原目录各留一份指引。清单累计标出 66 份归档原件和 66 份指引，基线仍为 1,196 份。下文保留首批审计统计。

## 2026-12-31 复核增补

主线 [886d6b99](https://github.com/2667598938/yanshi/tree/886d6b99f78febec3e506903e828681b19d96a34) 的文档核对详见[核验记录](specification-baseline/evidence/20261231-document-recheck/README.md)。除 R1-01A 增补及相应链接外，以下各表、字节、重复组和阻塞引用行号仍以 df91dd29 为准，按原版本定位。未新增搬移。

- K1 已切换为四通道并行。[项目状态](specification-baseline/management/STATUS.md)取代旧进度页。K3、K5 的人工用例差异见[旧预期对照](DOCUMENT-MAP.md#人工用例中的旧预期)。原清单仍受候选摘要约束。
- K9 已从固定提交重新读取全部 54 份原件，包括隔离分支 8 份。历史 ZIP 清单另有 4 行未核实。[原件核验](specification-baseline/evidence/20261231-document-recheck/README.md#原件核验)列出范围与缺口。
- [#319](https://github.com/2667598938/yanshi/issues/319) 四项任务和交接已可定位。12 项候选清单摘要相符，独审仍待完成。28 条失效链接均有[可用对照](specification-baseline/evidence/20261231-document-recheck/README.md#历史链接对照)，涉及四份需保留原字节的材料。

### 两次文档变更

- [#445](https://github.com/2667598938/yanshi/pull/445) 以 df91dd29 为基线建立[地图](DOCUMENT-MAP.md)、本审计和[逐文件清单](DOCUMENT-INVENTORY.csv)。64 份迁移材料按[迁移记录](#迁移记录和阻塞引用)查找，原位指引不重复计作原件。
- [#470](https://github.com/2667598938/yanshi/pull/470) 以 886d6b99 为复核快照，除地图和审计外，还校订了[入群设计](group-admission-design.md)、[群组增量](group-incremental-and-atmosphere.md)、[实现记录](implementation-status.md)、[人工交易](manual-commerce-operation.md)、[发布准备](release-readiness-2026-12-09.md)和[房间共享](room-sharing-2026-10-29.md)。核验包包括[说明](specification-baseline/evidence/20261231-document-recheck/README.md)、[逐项结果](specification-baseline/evidence/20261231-document-recheck/checks.json)和[摘要清单](specification-baseline/evidence/20261231-document-recheck/SHA256SUMS.txt)。

在 [42bdc963](https://github.com/2667598938/yanshi/tree/42bdc963b137b827689c23f28660e63b19d9c3cc) 补查当日新增的 9 个 issue，见[问题与资料对照](DOCUMENT-MAP.md#12-月-31-日新增问题)。按核验对象区分实收处置（#449）、AI 收费和凭据（#450、#451）、会员权益与重复操作（#452、#453、#471）、审计和待审列表（#454、#455）及梦校撤图（#469）。这些条目仅补充检索入口，不计入原清单统计，也不证明修复已通过验收。

### 归档后复查

将 CSV 的“归档去向”优先于“基线路径”解析，在 886d6b99 可定位全部 1,196 份资料和 64 份指引。与 df91dd29 逐项核对，1,193 份字节相同。另三份为[迁移记录](#迁移记录和阻塞引用)中列明的两份改链原件与实现记录。加上地图、审计和 CSV，覆盖该版可治理范围内的全部 1,263 份文件。本次修改后的文档仍按各自提交追溯。

将 [已归档的冒烟清单](archive/specification-baseline/evidence/20261209-deploy-readiness/SHA256SUMS.txt)计入，在 886d6b99 重算原有 94 份清单的 552 条路径。386 条相同、166 条不同、0 条缺失。仍有 27 份清单含差异。与 df91dd29 相比，新增差异均为 web 路径。

| 旧清单 | 新增差异 |
| --- | --- |
| [20261229-confirm-account](specification-baseline/evidence/20261229-confirm-account/SHA256SUMS.txt) | `web/src/components/SessionIssues.vue`、`web/tests/session-issues.test.js` |
| [20261229-image-codecs-ci](specification-baseline/evidence/20261229-image-codecs-ci/SHA256SUMS.txt) | `web/src/stores/timer.js`、`web/src/views/MeView.vue` |

所有差异合计涉及 65 个不同路径。被清单列明的证据原件未见摘要变化。历史代码摘要须绑定对应候选，不能据此推断新版本的运行结果。

## 口径与复核

- GitHub 的 main 与指定提交一致。普通 Git HTTPS 取回时返回 403，改用该提交的源码快照和仓库所有者连接。按原始字节及执行位重建的 Git 树为 `599bdf909282845dc6e58ef7dc94b0ea07469b7a`，与远端基线树一致。全仓检索覆盖 2,163 个跟踪文件。
- 基线 `docs/` 共 1,180 个文件。只读的 `management/` 20 个文件与三份入口另行核对，不计入清单。治理范围为 docs **1,157 个，69,252,915 字节**，rebuild **39 个，291,063 字节**，合计 **1,196 个，69,543,978 字节**。新增地图、审计、清单和指引均不回填基线。
- 逐文件读取原始字节并计算 SHA-256。按目录解析 1,004 份文本及压缩日志，包含 450 份 Markdown、269 份 JSON 和 59 份 gzip。149 张 PNG 全量解码并按缩略图核对主题。43 个 ZIP 在内存中读取 1,234 个非目录成员并核验 CRC，未执行包内内容。全文扫描、结构化提取与重点条款对读用于归类，未逐屏重演操作或对每条业务声明独立签字。
- [CSV](DOCUMENT-INVENTORY.csv) 每个基线路径一行。类别按主要用途分为当前有效 385、历史归档 98、证据留存 713。过期列的“是”指不能当作当前操作或验收依据，“部分”指仍有有效段落，“限域”仅适用于指定版本、候选、环境或用途，“否”表示未发现替代。未标冲突表示未识别出下表的差异。
- 清单中的 D 编号对应相同字节，K 编号对应下方不同口径。引用列给出样例及基线行号，包含上级目录命中。短路径中 `contracts/`、`spec/`、`validation/`、`prototype/`、`review-archives/`、`evidence/`、`management/` 和三份协议入口均相对 `docs/specification-baseline/`。空白不能证明可移动。

## 各目录在系统中的作用

| 基线范围 | 文件 | 字节 | 主要内容及判断 |
| --- | ---: | ---: | --- |
| docs 顶层 | 42 | 287,416 | 实现状态、用例、发布记录和 17 份 operation 说明。专题说明按场景使用，不能累加多轮测试数 |
| [adr](adr/) | 3 | 1,602 | 模板及积压 PR 批次收口决定，适用范围与 F1 架构 ADR 不同 |
| [design-2026-10-25](design-2026-10-25/) | 16 | 257,202 | 规则、PRD、架构、库表、离线同步、时序和旧 HTML。两份已迁移入口仅作兼容 |
| [ai-sprint](ai-sprint/20261207/) | 10 | 210,720 | 网关首批合同、交接、视觉复核，含 codex4 接口提案与 5 个集成脚本 |
| [four-codex](four-codex/) | 31 | 241,234 | 原派工 2、身份 14、学习与错题 9、协作及 CI 6。保留历史角色与原候选 |
| [screenshots](screenshots/) | 57 | 7,574,962 | 早期页面与四套图集。51 份移入 [archive/screenshots](archive/screenshots/) |
| [规范基线 README](specification-baseline/README.md) | 1 | 22,623 | 批准增量与阶段快照，决策回查 16 |
| [spec](specification-baseline/spec/) | 199 | 2,437,745 | 00–61 需求与审计 62，62–68 身份与架构 7，69–78 数据 10，79–173 接口与后续各域增量 101，174–186 原型 13，187–192 验收 6。含 5 份 TSV，同编号须带文件名 |
| [contracts](specification-baseline/contracts/) | 139 | 15,040,715 | 132 个主目录文件、7 份 trace 字段审计。含 78 个文件名带 `.candidate.` 的候选 |
| [prototype](specification-baseline/prototype/) | 37 | 6,085,153 | 5 份 HTML 与 32 张 PNG。F4-04 跨端联动，F4-01 至 03 保留阶段输入 |
| [validation](specification-baseline/validation/) | 6 | 41,256 | 5 个原型验证脚本和 1 个 F5 结构验证器，部分脚本会写回截图 |
| [evidence](specification-baseline/evidence/) | 487 | 21,638,858 | 日期包 405、串行交接 69、F5 固定来源 13。旧 SHA 只约束原版本 |
| [review-archives](specification-baseline/review-archives/) | 129 | 15,413,570 | 历史原件 41，A 准入、交接及 B 共 49，R-HIST 6，统一盘点 4，F4/F5 与版本评审及映射 29 |
| [rebuild/r1-01a](../rebuild/r1-01a/) | 39 | 291,063 | 根说明与依赖 3、后端 6、双向迁移 4、待审提案 2、测试及夹具 21、工具 3。首批全数原位保留，后续去向见[增补](#r1-01a-归档增补) |

### 架构与契约

**主应用。** Vue 3、Vite、Pinia 驱动界面。Dexie 按账号分库，学习写入与 outbox 入队在同一事务。FastAPI 通过 [GET records 和 POST commands](../server/app/routers/sync.py)处理 `/api/v1/sync` 下的拉取与幂等提交。换号、跨窗口冲突、图片上传与迟到回执都要核对归属。资料、申请、房间、消息、AI 会话和支付有独立业务接口。共学共享还要核对字段授权、到期和撤销。旧结构图中的个人密钥路径见 K6。

**工程设计。** [F1](specification-baseline/spec/63-f1-architecture-adr.md) 描述模块化单体、独立 worker、领域事务、outbox/inbox 与幂等消费。[F2](specification-baseline/spec/69-f2-erd-overview.md) 的 295 个逻辑表、2,867 个字段和 613 条外键是候选模型。实际主应用保留 SQLite 与 PostgreSQL 相关路径，隔离身份库另用 PostgreSQL。不得按字典计数推定已迁移。

**接口。** 七卷 OpenAPI 3.1.1 按 `paths` 下的 `operationId` 去重计 258，逐项与 [ID 清单](specification-baseline/contracts/operation-ids.source.txt)相等。core 57、learning 52、ai 35、social 29、owner 39、callbacks 1、f3-supplement 45。优先增量的 32 项另核。按调用主体、DTO 白名单、游标、幂等范围、版本冲突、SSE 与错误格式逐项对照代码。F3 的 RFC 9457 候选与[网关首批信封](ai-sprint/20261207/API-CONTRACT.md)不能直接互换。

**隔离身份。** [HTTP 工厂](../rebuild/r1-01a/backend/api.py)从归档加载十操作合同，覆盖渠道、挑战发放与核验、注册意图及确认、登录、刷新、会话列表和撤销、协议列表。使用 `yanshi_a1` 专用合成库。001 建表，002 为每代刷新凭据保存 CSRF 摘要，需独占锁及空凭据表。A5 的隔离页面、主应用登录和正式切换需要各自证据。

## 旧证据还能证明什么

| 范围 | 基线核对结果 | 处理 |
| --- | --- | --- |
| [R1 原件](specification-baseline/review-archives/unified-inventory-20261202/import-status.json) | `r1_full_import` 的 main 回读版本为 `f4360154592d6e2635208b041792000691f04643`。18 + 11 + 17 份原件在本基线 SHA-256 全符。三个 original.zip 内的 17、10、16 个文件成员均可按摘要匹配 | A 准入目录现有 21 份，新增的 `evidence/a5-*` 三份不在 18 份中。隔离分支的 8 份登记于 `deb4f444126905b90fef07dca35081ee347dc661`，df91dd29 审计时未重新下载，12 月 31 日已回读全部 8 份 |
| [历史盘点](specification-baseline/review-archives/R-HIST-round2/README.md) | 49 条 ZIP 记录中，当前 historical-originals/zips 的 38 个均能匹配清单。第二轮另有 [7 条回读](specification-baseline/review-archives/R-HIST-round2/remote-readback-delta.json)，合计 45 条历史核验记录 | F4-04 原包 1 条待归档，3 条隔离。96 个独立文件为 77 个父包成员匹配、2 个 Git blob 匹配、17 个待处置。保留 [#18](https://github.com/2667598938/yanshi/issues/18)，不导入隔离包 |
| 12 月 7–9 日 | [交接](specification-baseline/evidence/serial-handoff-20261207/README.md)基准 `591ad256`。8 日 7 包 23 份，9 日 18 包 103 份。含登录、商业、客服、公告、帮助与部署检查 | 旧浏览器截图与环境观察保留复现价值。[已迁入的 HTTP 冒烟](archive/specification-baseline/evidence/20261209-deploy-readiness/README.md)绑定迁移 `b4d6f8a0c2e4`，AI 计费跳过 |
| 12 月 28–30 日 | 28 日 47 包 179 份，侧重 AI、支付、运营和媒体。29 日 46 包 95 份，侧重同步、错题、房间与集成。30 日 5 包 5 份，侧重账号恢复、游客升级与门禁工具 | 98 份 README 中 88 份提及旧基准 `89aee4c7`。按具体候选重新确认。检查范围见[工作流覆盖记录](specification-baseline/evidence/20261230-workflow-coverage/README.md) |
| [交付矩阵](specification-baseline/management/DELIVERY-CROSSWALK.tsv) | `verification_status` 的 1,773 行中，1,668 未对账，51 项专项运行通过，44 项历史覆盖，4 项历史部分覆盖，4 项本地前端检查，1 项旧排行边界，1 项本地测试与 CI 部分覆盖 | 以原表逐行核对。48 项身份记录绑定 `70a64119`，44 + 4 项均需精确版本复审。正式放行另看 audit_status 与 release_status |

**摘要复查。** 逐条核对 evidence 内 94 份 `SHA256SUMS.txt`，按包内相对路径或仓库相对路径解析。含根 README 和完整证据 README 路径的混合清单按仓库根解析。552 条中 390 一致、162 变更、0 缺失。67 份清单全部一致，27 份含差异。变更涉及 61 个不同路径，按条数分为 web 72、server 35、docs 49、tools 4、工作流 1、根 README 1。未见 `evidence/` 内被列明的原件摘要变化。旧清单与今天的代码或台账不一致时，回到当时的 SHA，不重写清单。[#352 清单](specification-baseline/evidence/20261229-image-codecs-ci/SHA256SUMS.txt)即有 70 条一致、15 条变化。

**发布判断。** [F5 门禁](specification-baseline/spec/192-f5-release-gates-and-review.md)仍列 11 类阻断，第一切片 8 项检查未跑。真实邮件、支付退款、外部登录、跨网媒体、容量及恢复演练仍需相应证据。[#429](https://github.com/2667598938/yanshi/pull/429) 合入时未重跑媒体负载。[此前两次 SDK 全互订](sfu-room-operation.md#426-全互订复测)仅收齐 1,110 和 1,144 路首帧，目标 1,200。保持 [#426](https://github.com/2667598938/yanshi/issues/426) 和 [#431](https://github.com/2667598938/yanshi/issues/431) 的发布限制。未检查线上开关，未调用生产或真实外部服务。

## 冲突与过期结论清单

下表既列相互矛盾的陈述，也列同一主题在不同版本、环境或证据层级下的差异。K 编号可在逐文件清单反查相关路径。

| 编号 | 容易混用的记录 | 核对结果和清理建议 |
| --- | --- | --- |
| K1 | [根入口](../README.md)的四人开工、[旧派工](four-codex/codex-1/)与[当前协议](specification-baseline/COLLABORATION-PROTOCOL.md#当前协作模式) | df91dd29 当时为串行空闲。旧分支不可据此领任务。建议入口维护者把历史分工移到当前说明后 |
| K2 | [10 月规则](design-2026-10-25/PRD-当前规则.md)与[决策 16](specification-baseline/spec/16-decision-log.md)都带权威措辞 | 10 月包说明当时实现。规则变更按批准条款和后续增量核定，用需求 ID 连接人工用例和交付矩阵 |
| K3 | [密码内测](archive/functional-qa-2026-10-29.md)、[开放目标](upgrade-53-61.md)、验收清单开头及 T225 | [代码默认](../server/app/config.py)为密码专用关闭、email、qq.com、上限 100。GitHub 与 10,000 是另列的开放配置。将默认、目标和已部署三栏分开 |
| K4 | [双栏玻璃卡](archive/login-layout-2026-10-28.md)与[像素小屋](pixel-login-2026-10-28.md)，旧 Neural 与[阅读空间](neural-ai-and-brand-2026-10-28.md) | 视觉已更替，账号修复仍可追溯。保留 10 月 28 日图库和原图集跳转 |
| K5 | [四人记录](archive/student-workflow-repair-2026-10-29.md)、[席位](room-seats-rules.md)、[旧房型](archive/room-type-edit-2026-10-30.md)、[共享](room-sharing-2026-10-29.md)及 [SFU](sfu-room-operation.md) | 四席展示不决定硬上限。共享按 SOC-D05，mesh 6 人与 SFU 25 人分开记录，发出订阅请求不能证明收到首帧 |
| K6 | [旧个人 Key 说明](ai-capabilities.md)、[网关合同](ai-sprint/20261207/API-CONTRACT.md)与[同名提案](ai-sprint/20261207/codex4/API-CONTRACT.md) | [主路由](../server/app/routers/ai.py#L194)中 GET 返回未配置、PUT 返回 403、DELETE 可清历史。提案仍需核对采纳情况。建议改为一份路由表加提案差异 |
| K7 | [79 总纲](specification-baseline/spec/79-f3-api-contract-overview.md)的六卷 212、Owner 38 与当前七卷 258 | 当前前六卷 213，Owner 39，[补卷](specification-baseline/contracts/openapi-f3-supplement.json) 45。保留旧版本分母。按 B08 复核原件和引用，不能用数量相等替代验证 |
| K8 | [002 待裁定原件（已归档）](archive/rebuild/r1-01a/review-pending/README.md)与[已采用说明](../rebuild/r1-01a/BLOCKERS.md) | [迁移器](../rebuild/r1-01a/tools/migrate.py)已读 001、[002](../rebuild/r1-01a/migrations/002.up.sql)。旧 SQL 不执行，保留审议轨迹，避免把同一列添加两次 |
| K9 | 历史准入 18/18、[A5 后补](specification-baseline/review-archives/R1-01A-admission/evidence/a5-formal-entry-admission.md)与[身份集成](../rebuild/r1-01a/INTEGRATION.md) | 18 为原件数。48 项运行合同的原始 result 均为 not_run。后续覆盖另计，[#27](https://github.com/2667598938/yanshi/issues/27) 逐片独审仍开放 |
| K10 | [F4 主链 18/18](specification-baseline/spec/186-f4-04-f5-handoff.md)、HTTP 的 18 项通过、[F5 结构 pass](specification-baseline/contracts/f5-independent-validation.results.json) | 分开标明合成原型、开发环境和结构验证。555 项生产验收均未跑，114 项不变量包含在 555 内，不重复计数 |
| K11 | [发布清单](release-readiness-2026-12-09.md)写 1,702 未对账且 Azure 仅保留，[矩阵](specification-baseline/management/DELIVERY-CROSSWALK.tsv)和[工作流](../.github/workflows/release-azure.yml)另有记录 | 本基线未对账 1,668，差 34 行。阿里云目标与 main CI 后仍可触发的 Azure 镜像流程并存。按版本生成统计，分开标注构建、推广和生产操作 |
| K12 | [Pillow 回补](specification-baseline/evidence/20261228-ai-pillow-backport/README.md)、[#345 失败](specification-baseline/evidence/20261229-ci-gate-343/checks.json)、[#352 通过](specification-baseline/evidence/20261229-image-codecs-ci/checks.json)和[独审失败](specification-baseline/evidence/20261229-review-352/README.md) | `b3238847` 到 `a2438145` 已移除 Pillow。后者 CI 通过，独审仍发现账号与库错配、清理误删等风险。保留失败链并绑定提交 |
| K13 | [旧帮助浏览器记录](specification-baseline/evidence/20261209-help-browser/README.md)仅纯文本、无相关度；早期公告仅核对部分展示 | 新版[帮助](help-center-operation.md)支持富文本与全文检索，[公告](notice-operation.md)还有弹窗。按[可见性专项](specification-baseline/evidence/20261228-help-visibility/README.md)补查停用分类，旧截图不可外推 |

## 重复内容清单

按原始 SHA-256 分组，共 **22 组、48 个文件、26 个额外路径**。每组只计一份时，额外逻辑字节合计 2,581,371。Git 可共享相同 blob，这个数字不能算成磁盘回收量。完整路径和每份摘要可在 CSV 按 D 编号筛选。

| 编号 | 同字节材料 | 处理建议 |
| --- | --- | --- |
| D01、D03、D07、D13 | atomic-page-handoff、cross-end-handoff、f4-direct-scenarios、page-registry 各有候选、源和 F4-04 快照三份 | 以合同供查阅，来源和锁定快照留存 |
| D02、D06、D10、D14 | atomic-trace 2.7.11、domain-gap-dependency 2.7.13、priority 2.7.8、stage-gate 2.7.15 与对应 sources | 受 [F5 源锁](specification-baseline/contracts/f5-source-lock.json)约束，禁止按文件名覆盖 |
| D04、D05、D11、D15、D19 | cross-end-validation、direct-audit、operation-ids、summary-validation、186 交接分别与来源副本相同 | 在索引合并阅读入口，原始验证路径不动 |
| D08、D18 | F5 与 R1 结构结果各有一份[交接副本](specification-baseline/evidence/serial-handoff-20261207/) | 同一次结果只计一次 |
| D09、D12、D16 | callbacks 与 remote-evidence、owner-page-design 和 user-page-design 的候选与来源 | 下一版用清单标明别名和角色，保留当前读回依据 |
| D17 | [注册成功](specification-baseline/evidence/20261209-auth-policy-browser/03-registered-user.png)与[密码登录成功](specification-baseline/evidence/20261209-auth-policy-browser/05-password-login-success.png)像素文件完全相同 | 保留两条步骤记录，复验时另存能区分动作的断言和截图 |
| D20 | [F4-02](specification-baseline/prototype/f4-02-user-preview.html)与 [user-preview-source](specification-baseline/prototype/user-preview-source.html) | 导航只展示阶段入口，原始来源供追踪 |
| D21、D22 | A 准入 ZIP 在交接包再存，交接 ZIP 在 B 包再存 | 冻结嵌套交付链，不拆包重压 |

另有 **42 对近似材料**。对 Markdown、JSON、HTML、SQL、Python 以去重行比对，JSON 先按键排序并缩进，收合空白后保留至少 12 个字符的行。相同行字符数之和至少 250 且占并集不低于 80% 才列入，排除字节相同项。例见 atomic-trace 2.7.10 与 2.7.11、四组 viewport 结果。短行可能承载视口和数值差异，即使评分 1.000 也不能据此删档。另有 316 个跟踪文件与至少一个 ZIP 成员同摘要，CSV 列首个来源供核查。

## 迁移记录和阻塞引用

移动前按完整路径、相对路径、文件名、词干、目录名及编码形式执行全仓 `git grep -n -I -i -F -f - -- .`，再核对相对链接、目录通配、脚本读写及清单。历史 ZIP 成员表中的路径仅描述压缩包内部。页面 CSS 类 `me-page` 与截图文件名同词，已确认未引用图片。

- 首批迁入 [archive](archive/) 的 64 份包括 8 份顶层报告、1 份 AI 视觉复核、51 份旧图集文件、4 份部署冒烟记录。原目录各留一个 `文件主名.ARCHIVED.md`，合计 15,285 字节。按原件减指引，原目录少 6,830,505 字节，仓库仍保存全部内容。
- 62 份字节不变。[旧布局](archive/login-layout-2026-10-28.md)和[旧图集入口](archive/screenshots/neural-ai-20261027/index.html)只改 3 处相对链接，共增加 24 字节。基线摘要保留在 CSV。[实现记录](implementation-status.md)同步改正 5 处链接并标明内测时点。
- 回查原件时按 CSV 的基线路径查看固定提交。原路径的同名指引供人查找，不能替代代码所需的 JSON、图片或 SQL 文件。以下路径未迁移。

| 阻塞路径或目录 | 可复查的引用 | 保留原因 |
| --- | --- | --- |
| R1-01A-admission/contracts | [工厂](../rebuild/r1-01a/backend/api.py#L18)、[容量脚本](../rebuild/r1-01a/tests/run_identity_capacity.sh#L41)、[身份工作流](../.github/workflows/r1-identity.yml#L47)、[检查工具](../tools/codex_pr_status.py#L151) | 工厂和容量脚本读取十操作 JSON，工作流按测试目录收集用例，检查工具要求身份工作流 |
| sources、F5 合同、F4 原型 | [verify_f5](specification-baseline/validation/verify_f5.py)、[联动测试](specification-baseline/validation/test_linked.py)、[Owner 预览](specification-baseline/validation/test_owner_preview.py) | 源锁绑定 13 份原件，测试读取 HTML 并按场景生成截图 |
| room-seats-rules、ai-mobile.png | [房间服务](../server/app/services/room.py#L892)、[席位测试](../server/app/tests/test_room_seats.py#L7)、[人工交易冒烟](specification-baseline/evidence/20261208-manual-commerce-browser/smoke.py#L17) | 代码、测试或上传样例仍依赖 |
| phase0、品牌登录、设计包、共享规则、发布清单 | [根 README](../README.md#L157)、[架构入口](../server/docs/ARCHITECTURE.md)、[服务器说明](../server/README.md#L93) | 根及服务端有导航，另有网关合同与路由安全证据链接 |
| 首轮派工、12 月 8 日环境核查、Pillow 与 #345、#352、SFU | [队列](specification-baseline/management/FOUR-CODEX-QUEUE.json#L4814)、[对账](specification-baseline/management/RECONCILIATION-2026-12-08.md#L84)、[交接台账](specification-baseline/management/HANDOFF-REGISTER.json#L1309)、[项目状态](specification-baseline/management/PROJECT-STATUS.md#L5) | 目录白名单、证据路径与审核链仍在使用 |
| R-HIST、R1 原件与统一入库记录 | [工程索引](specification-baseline/ENGINEERING-INDEX.md)、[开发入口](specification-baseline/DOUBAO-START-HERE.md)、[领取合同](specification-baseline/management/NEXT-TASK.md) | 旧凭证仍是审计来源，保留原始路径及摘要 |
| 浏览器包、rebuild | [帮助冒烟](specification-baseline/evidence/20261209-help-browser/smoke.py#L59)、[专项触发范围](../.github/workflows/r1-identity.yml)、[迁移工具](../rebuild/r1-01a/tools/migrate.py) | 浏览器脚本按自身目录读写，身份工作流按目录收集测试。旧提案与 SQL 已[归档](archive/rebuild/r1-01a/README.md)，原位只留指引 |

## 后续清理优先级

1. **先纠正验收分母。** 在后续发布清单中从 TSV 生成版本化统计，分别展示结构、运行、独审和发布。每次附候选 SHA、实际目标、失败和跳过项。优先核对 K3、K6、K7、K9–K12。
2. **控制证据增长。** 基线有 145 个名为 README.md 的文件共 472,238 字节，其中 evidence 有 124 个共 423,498 字节。体积集中在同级附件，尤其登录策略 3,074,774 字节、帮助反馈搜索 1,546,470 字节、客服评价 1,276,113 字节。新包在 README 只写范围、结论与附件索引，按步骤保留必要截图、摘要及失败证据。
3. **收拢原型和合同入口。** prototype 的 PNG 合计 5,303,053 字节。保留可重现的 18 条场景和视口差异。新版本只新增变化画面。合同按 operationId、来源版本和增量索引，公共内容用别名指向原件。先迁移消费者并复核源锁，再评估存储调整。
4. **保持档案链完整。** 历史 ZIP 子目录 13,683,750 字节。按 #18 清理待处置项，隔离包只留安全处置记录。任何物理去重均需先核对版本、授权、摘要和全部读取路径。
