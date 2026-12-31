# 2026-12-31 文档与证据复核

[文档地图](../../../DOCUMENT-MAP.md) · [审计](../../../DOCUMENT-AUDIT.md) · [结构化结果](checks.json) · [本包校验值](SHA256SUMS.txt)

规范与代码核对基线为 [main `886d6b99f78febec3e506903e828681b19d96a34`](https://github.com/2667598938/yanshi/tree/886d6b99f78febec3e506903e828681b19d96a34)。下列结果证明原件、路径和版本的关系。未执行生产操作、重新运行历史业务用例或代签独立审核。

## 房间候选

[问题 #319](https://github.com/2667598938/yanshi/issues/319) 提到的四项在[交接核对](../20261229-delivery-checkpoint/README.md)后已有登记。当前[历史队列](../../management/FOUR-CODEX-QUEUE.json)的 `history` 和[交接表](../../management/HANDOFF-REGISTER.json)的 `handoffs` 中，每项各命中一次。按 ROOM-08 → 09 → 10 → 11 → 12 依赖顺序核对。原规范为 `89aee4c75d0fcfc61aec987359e27d28b3112d67`。

| 原件和 PR | 处理范围 | 代码 → 含证据的候选 | 变更路径 | 候选摘要命中 | [矩阵](../../management/DELIVERY-CROSSWALK.tsv)引用 |
| --- | --- | --- | ---: | ---: | --- |
| [ROOM-09](../20261229-room-session-switch/README.md) · [#315](https://github.com/2667598938/yanshi/pull/315) | 同页换号、重登、草稿和心跳隔离 | [`10b4419391`](https://github.com/2667598938/yanshi/commit/10b4419391d7f8a0b80fdeb1eb3f7955328b9397) → [`4900a2e648`](https://github.com/2667598938/yanshi/commit/4900a2e64872438207ef6dc1b9faeb7b577b4a01) | 16 | 1/1 | SOC-D03, SOC-D04, SOC-D13 |
| [ROOM-10](../20261229-room-sharing-expiry/README.md) · [#316](https://github.com/2667598938/yanshi/pull/316) | 共享到期后清理并在前台重新读取 | [`75b2af0bdb`](https://github.com/2667598938/yanshi/commit/75b2af0bdb4cd68b0b5662b90f9421cd28a3bc7b) → [`3cf79cf7ae`](https://github.com/2667598938/yanshi/commit/3cf79cf7aedc540ca10156979981043a2383008f) | 10 | 1/1 | SOC-D05, SOC-D13 |
| [ROOM-11](../20261229-room-sharing-revoke/README.md) · [#317](https://github.com/2667598938/yanshi/pull/317) | 阻止撤权后的迟到轮询和旧编辑 | [`69b5e34a9c`](https://github.com/2667598938/yanshi/commit/69b5e34a9c65bb6dc04ef031ade7aa4951d338f0) → [`6f4a62452c`](https://github.com/2667598938/yanshi/commit/6f4a62452cad2ca869ba64ec963bb2519ba15d1a) | 11 | 1/1 | SOC-D05, SOC-D13 |
| [ROOM-12](../20261229-room-network-recovery/README.md) · [#318](https://github.com/2667598938/yanshi/pull/318) | 断网隐藏同伴明细，丢失撤权回执后重读 | [`ffbb359607`](https://github.com/2667598938/yanshi/commit/ffbb3596077741b87f173b6476f8cacaaf8dbccd) → [`2c7ef65f2d`](https://github.com/2667598938/yanshi/commit/2c7ef65f2d1d7dd8f9ca1f68797f4d78ea2386aa) | 10 | 9/9 | SOC-D05, SOC-D13 |

- 四个草稿 PR 均已关闭，GitHub 未标记直接合入。将各候选与本次基线比较，四个共同祖先分别等于各自候选，说明提交已在主线历史中。每个 PR 比其基线多两次提交，后一次只增加 README 和 SHA256SUMS。任务、交接与 PR 的变更路径集合逐项相同。
- 先按交接的 `evidence_sha256` 查 README，再按候选 SHA 读取清单和其中的文件。四份清单和四份 README 在本次基线仍一致。12 项中 **9 项**在基线保持相同字节，ROOM-12 的浏览器检查、前端 API 入口和房间视图已变化，路径见 [different_on_baseline](checks.json)。复核原提交时用原摘要，验证新实现时需另跑。
- 矩阵按 `evidence_refs` 分隔后的完整路径匹配。SOC-D03、D04 记录 ROOM-09 的代码提交，D05、D13 记录 ROOM-12 的代码提交。同一行可引用多份证据，单看 `candidate_sha` 会漏掉中间候选。
- 四项均为 `status=blocked`、`integration_ci=not_run`、`audit_status=pending`、`release_status=blocked`。逐个候选只查到两次 Codex task status 快照，原 PR 的 review 列表均为空。未据此认定集成通过或独审完成。保留 #319，由平台按[当前状态](../../management/STATUS.md)核对登记，独审须绑定准确版本。

## 原件核验

### R1 入库

按[入库清单](../../review-archives/unified-inventory-20261202/import-status.json)的两组路径读取远端原始字节，比较字节数、Git blob ID 和 SHA-256。[主线固定版本](https://github.com/2667598938/yanshi/tree/f4360154592d6e2635208b041792000691f04643)含准入 18、交接 11、B 研究 17，[隔离版本](https://github.com/2667598938/yanshi/tree/deb4f444126905b90fef07dca35081ee347dc661)含 CI 8。**54/54 相符**，仅说明这些文件曾按原样入库。18/18 不能代替 [48 项运行合同](../../review-archives/R1-01A-admission/contracts/runtime-acceptance.candidate.json)审查。独审另见 [#27](https://github.com/2667598938/yanshi/issues/27)。

### 历史包与散件

[问题 #18](https://github.com/2667598938/yanshi/issues/18) 的[包清单](../../review-archives/historical-originals/inventory/archive-inventory.csv)和[散件清单](../../review-archives/historical-originals/inventory/standalone-inventory.csv)各自从第 2 行计数据。只比较内容摘要，不执行包内代码。按以下步骤可复算 [checks.json](checks.json) 中的行号映射。

1. 在本次基线的 [zips](../../review-archives/historical-originals/zips/) 读取 38 包。按[增量记录](../../review-archives/R-HIST-round2/remote-readback-delta.json)中各自的固定提交重取另 7 包，四份来自隔离分支，三份来自主线。7 份均相符，与 R1 入库清单有交集，不能累加成 61 份独立原件。
2. 用包的 SHA-256 连接清单，逐包读取非目录成员并校验 CRC，45 包共 1,258 项。49 行中第 27 行 F4-04 仍缺原包证明。第 35、36、40 行按[旧记录](../../review-archives/R-HIST-round2/README.md)保持隔离，其中 35、36 预期摘要相同。路径映射不能补足缺失原件。
3. 对 96 行散件（89 个不同摘要），先匹配上述成员的 SHA-256，再匹配基线跟踪的 docs 和 rebuild 文件。77 行命中包内成员，2 行仅匹配 [第 73 行原型](../../prototype/f4-04-linked-preview.html)和[第 84 行路径表](../../review-archives/F5/path-map.json)。余下 17 行为 42、45、82、83、85–97，仅表示此次范围内未匹配。
4. 原表标为包内重复的 78 行中，差异是第 73 行。本次只有原型文件字节可核，不能借它证明整包入库。原表另外 18 行中第 84 行能找到同字节文件。保留原分类，不解除历史核验阻断。

## 历史链接对照

扫描 docs 与 rebuild 的 Markdown 行内链接以及 HTML 的 href、src，跳过围栏代码、站外 URL 和纯片段。以下 27 处均以规范目录为相对根，按原页面所在目录解析会失败。逐项核对版本清单，目标 SHA-256 全部相符。保留原文，左列定位原行，右列打开目标。

**[spec/104-f3-v2.7.7-review.md](../../spec/104-f3-v2.7.7-review.md)** · [版本清单](../../contracts/review-v2.7.7.manifest.json) · 12 项

| 原行 | 原链接按规范根目录定位 |
| ---: | --- |
| [L17](https://github.com/2667598938/yanshi/blob/886d6b99f78febec3e506903e828681b19d96a34/docs/specification-baseline/spec/104-f3-v2.7.7-review.md#L17) | [spec/104-f3-priority-operation-contracts.md](../../spec/104-f3-priority-operation-contracts.md) |
| [L17](https://github.com/2667598938/yanshi/blob/886d6b99f78febec3e506903e828681b19d96a34/docs/specification-baseline/spec/104-f3-v2.7.7-review.md#L17) | [spec/104-f3-priority-field-trace.tsv](../../spec/104-f3-priority-field-trace.tsv) |
| [L17](https://github.com/2667598938/yanshi/blob/886d6b99f78febec3e506903e828681b19d96a34/docs/specification-baseline/spec/104-f3-v2.7.7-review.md#L17) | [contracts/openapi-f3-priority.candidate.json](../../contracts/openapi-f3-priority.candidate.json) |
| [L18](https://github.com/2667598938/yanshi/blob/886d6b99f78febec3e506903e828681b19d96a34/docs/specification-baseline/spec/104-f3-v2.7.7-review.md#L18) | [spec/105-f3-atomic-trace.md](../../spec/105-f3-atomic-trace.md) |
| [L18](https://github.com/2667598938/yanshi/blob/886d6b99f78febec3e506903e828681b19d96a34/docs/specification-baseline/spec/104-f3-v2.7.7-review.md#L18) | [contracts/atomic-trace-v2.7.7.candidate.json](../../contracts/atomic-trace-v2.7.7.candidate.json) |
| [L19](https://github.com/2667598938/yanshi/blob/886d6b99f78febec3e506903e828681b19d96a34/docs/specification-baseline/spec/104-f3-v2.7.7-review.md#L19) | [spec/106-f3-f2-model-gaps.md](../../spec/106-f3-f2-model-gaps.md) |
| [L19](https://github.com/2667598938/yanshi/blob/886d6b99f78febec3e506903e828681b19d96a34/docs/specification-baseline/spec/104-f3-v2.7.7-review.md#L19) | [spec/107-f3-schema-regression.md](../../spec/107-f3-schema-regression.md) |
| [L20](https://github.com/2667598938/yanshi/blob/886d6b99f78febec3e506903e828681b19d96a34/docs/specification-baseline/spec/104-f3-v2.7.7-review.md#L20) | [spec/108-f3-event-consumer-refinement.md](../../spec/108-f3-event-consumer-refinement.md) |
| [L20](https://github.com/2667598938/yanshi/blob/886d6b99f78febec3e506903e828681b19d96a34/docs/specification-baseline/spec/104-f3-v2.7.7-review.md#L20) | [contracts/f3-new-events.candidate.schema.json](../../contracts/f3-new-events.candidate.schema.json) |
| [L20](https://github.com/2667598938/yanshi/blob/886d6b99f78febec3e506903e828681b19d96a34/docs/specification-baseline/spec/104-f3-v2.7.7-review.md#L20) | [contracts/event-consumer-registry-v2.7.7.candidate.json](../../contracts/event-consumer-registry-v2.7.7.candidate.json) |
| [L21](https://github.com/2667598938/yanshi/blob/886d6b99f78febec3e506903e828681b19d96a34/docs/specification-baseline/spec/104-f3-v2.7.7-review.md#L21) | [spec/109-f3-tool-config-closure.md](../../spec/109-f3-tool-config-closure.md) |
| [L21](https://github.com/2667598938/yanshi/blob/886d6b99f78febec3e506903e828681b19d96a34/docs/specification-baseline/spec/104-f3-v2.7.7-review.md#L21) | [contracts/ai-tool-expansion-v2.7.7.candidate.json](../../contracts/ai-tool-expansion-v2.7.7.candidate.json) |

**[review-archives/v2.7.15/README.md](../../review-archives/v2.7.15/README.md)** · [版本清单](../../review-archives/v2.7.15/manifest.json) · 9 项

| 原行 | 原链接按规范根目录定位 |
| ---: | --- |
| [L9](https://github.com/2667598938/yanshi/blob/886d6b99f78febec3e506903e828681b19d96a34/docs/specification-baseline/review-archives/v2.7.15/README.md#L9) | [spec/165-f3-ai-commerce-field-batch03.md](../../spec/165-f3-ai-commerce-field-batch03.md) |
| [L10](https://github.com/2667598938/yanshi/blob/886d6b99f78febec3e506903e828681b19d96a34/docs/specification-baseline/review-archives/v2.7.15/README.md#L10) | [spec/166-f3-ai-runtime-quote-slice.md](../../spec/166-f3-ai-runtime-quote-slice.md) |
| [L11](https://github.com/2667598938/yanshi/blob/886d6b99f78febec3e506903e828681b19d96a34/docs/specification-baseline/review-archives/v2.7.15/README.md#L11) | [spec/167-f3-wallet-allocation-and-settlement.md](../../spec/167-f3-wallet-allocation-and-settlement.md) |
| [L12](https://github.com/2667598938/yanshi/blob/886d6b99f78febec3e506903e828681b19d96a34/docs/specification-baseline/review-archives/v2.7.15/README.md#L12) | [spec/168-f2-m05-m06-m10-m11.md](../../spec/168-f2-m05-m06-m10-m11.md) |
| [L13](https://github.com/2667598938/yanshi/blob/886d6b99f78febec3e506903e828681b19d96a34/docs/specification-baseline/review-archives/v2.7.15/README.md#L13) | [spec/169-f3-membership-payment-refund-campaign.md](../../spec/169-f3-membership-payment-refund-campaign.md) |
| [L14](https://github.com/2667598938/yanshi/blob/886d6b99f78febec3e506903e828681b19d96a34/docs/specification-baseline/review-archives/v2.7.15/README.md#L14) | [spec/170-f3-ai-commerce-consumer-constraints.md](../../spec/170-f3-ai-commerce-consumer-constraints.md) |
| [L15](https://github.com/2667598938/yanshi/blob/886d6b99f78febec3e506903e828681b19d96a34/docs/specification-baseline/review-archives/v2.7.15/README.md#L15) | [spec/171-f3-owner-commerce-ai-control-plane.md](../../spec/171-f3-owner-commerce-ai-control-plane.md) |
| [L16](https://github.com/2667598938/yanshi/blob/886d6b99f78febec3e506903e828681b19d96a34/docs/specification-baseline/review-archives/v2.7.15/README.md#L16) | [spec/172-f3-exit-and-f4-handoff.md](../../spec/172-f3-exit-and-f4-handoff.md) |
| [L17](https://github.com/2667598938/yanshi/blob/886d6b99f78febec3e506903e828681b19d96a34/docs/specification-baseline/review-archives/v2.7.15/README.md#L17) | [spec/173-f3-validation-and-local-review.md](../../spec/173-f3-validation-and-local-review.md) |

**[review-archives/F5/README.md](../../review-archives/F5/README.md)** · [版本清单](../../review-archives/F5/manifest.json) · 6 项

| 原行 | 原链接按规范根目录定位 |
| ---: | --- |
| [L5](https://github.com/2667598938/yanshi/blob/886d6b99f78febec3e506903e828681b19d96a34/docs/specification-baseline/review-archives/F5/README.md#L5) | [spec/187-f5-unified-acceptance-matrix.md](../../spec/187-f5-unified-acceptance-matrix.md) |
| [L6](https://github.com/2667598938/yanshi/blob/886d6b99f78febec3e506903e828681b19d96a34/docs/specification-baseline/review-archives/F5/README.md#L6) | [spec/188-f5-engineering-invariant-specs.md](../../spec/188-f5-engineering-invariant-specs.md) |
| [L7](https://github.com/2667598938/yanshi/blob/886d6b99f78febec3e506903e828681b19d96a34/docs/specification-baseline/review-archives/F5/README.md#L7) | [spec/189-f5-slice-admission.md](../../spec/189-f5-slice-admission.md) |
| [L8](https://github.com/2667598938/yanshi/blob/886d6b99f78febec3e506903e828681b19d96a34/docs/specification-baseline/review-archives/F5/README.md#L8) | [spec/190-f5-implementation-and-migration-plan.md](../../spec/190-f5-implementation-and-migration-plan.md) |
| [L9](https://github.com/2667598938/yanshi/blob/886d6b99f78febec3e506903e828681b19d96a34/docs/specification-baseline/review-archives/F5/README.md#L9) | [spec/191-f5-f4-remediation.md](../../spec/191-f5-f4-remediation.md) |
| [L10](https://github.com/2667598938/yanshi/blob/886d6b99f78febec3e506903e828681b19d96a34/docs/specification-baseline/review-archives/F5/README.md#L10) | [spec/192-f5-release-gates-and-review.md](../../spec/192-f5-release-gates-and-review.md) |

另有第 28 处在 [Pillow 旧记录第 7 行](../20261228-ai-pillow-backport/README.md#L7)。脚本已由 [#352](https://github.com/2667598938/yanshi/pull/352) 移除，保留[历史版本](https://github.com/2667598938/yanshi/blob/bbd66197856bb3bac26c64b0f50e24dc86cb2fa9/server/scripts/pillow_backport.py)供追溯，Git blob 为 `8238c531bab1c81acf98baf718fd5599905ac366`。现行依赖处理须看当前工作流。

## 复核方法

从本目录运行 `sha256sum -c SHA256SUMS.txt` 核对本包。复查历史材料时按 [checks.json](checks.json) 中的完整提交读取原路径。房间证据清单只有文件名的条目相对于清单目录，带仓库路径的条目从仓库根定位。包校验通过只证明本次记录完整。
