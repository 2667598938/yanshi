# M04、M07字段和复合约束
保留原13组及32操作，以下只提出增量候选；不执行DDL。
## M04
| 约束 | 内容 |
| --- | --- |
| composite_fk | (account_id,attempt_id) -> exam_attempts(account_id,id)；(attempt_id,paper_version_id) -> exam_attempts(id,paper_version_id); (paper_version_id,item_id) -> paper_items(paper_version_id,id) [requires candidate.paper_version_id or equivalent locked constraint]；device_id from trusted session; same account, original epoch not authorization |
| unique | (attempt_id,device_id,client_op_id)；non-null receipt_id；exam_submissions(attempt_id)；exam_answer_versions(attempt_id,item_id,answer_revision)；submission_answers(submission_id,item_id) |
| lock | principal authorization guard → attempt → answer/candidate rows → submission → scoring version → receipt/outbox. Deadline job and takeover use same order. Never acquire a lower-rank lock after higher; no provider call inside transaction. |
| field_decision | wire client_key→client_op_id; observed_at→client_observed_at; evidence→typed evidence_refs; request_hash and server_received_at server-generated; item/attempt/account fixed; formal answer ID namespace separate. Composite candidate paper_version_id proposed, not automatically added. |
| negatives | deadline race；old epoch；empty submission；foreign item；same key different hash；candidate ID supplied as formal answer；concurrent takeover |
## M07
| 约束 | 内容 |
| --- | --- |
| composite_fk | material_extraction_versions.material_version_id -> material_versions.id；(extraction_version_id,material_version_id) must match exact locator version; registered JSON refs require typed relational edge or equivalent validated transaction, not raw JSON FK；derived object_ref inherits current source reference authority, not object possession |
| unique | (material_version_id,extractor_key,extractor_version,normalization_version,source_content_hash) candidate; ready immutable; retry attempts separate；reading_positions(account_id,material_id) candidate per agreed scope；bookmark identity id; request-key idempotency not dedup all same-page bookmarks |
| lock | current auth guard → material root/version → object/reference → extraction version → author annotation or reading position → receipt/outbox; extraction external work outside tx, activate only verified source still valid. |
| field_decision | page=1-based; per-page normalized Unicode code points [start,end); rect normalized display coordinates after rotation; bounds verified from source geometry. No automatic offset relocation; new extraction selection explicit. Reuse material_annotations.kind=bookmark candidate rather than create duplicate bookmark table. |
| negatives | stale extraction；cross-account selection；out-of-bounds offset；page out of range；rect overflow；quarantine object；revocation before egress；no text |

## 本轮10项接口专项准入
| 操作 | 守卫 | 状态 |
| --- | --- | --- |
| review.cycle.pause | 锁target→cycle；暂停不吞轮次，取消提醒意图不删历史；active CAS | blocked-not-merged |
| review.cycle.resume | 锁target→cycle；恢复原轮次及当前待办，禁止复活archived；不补造历史完成 | blocked-not-merged |
| review.history.list | target root先授权；固定历史版本及证据；游标绑定目标/权限，不默认返回答案 | blocked-not-merged |
| review.plan.preview | 受权档案预算、待办快照及规则版本；预览无正式轮次改变；采纳合同另核 | blocked-not-merged |
| exam.writer.takeover | M04当前session设备+用途确认；锁attempt、epoch递增；截止不变 | blocked-not-merged |
| exam.answer.candidate.submit | M04 client_key与request_hash、固定卷题项、可信接收时间；仅候选 | blocked-not-merged |
| exam.answer.candidate.resolve | M04 CAS候选状态；仅reject/retain_non_strict；禁止写正式答案 | blocked-not-merged |
| exam.score.suggest | M06/M05确认交付Run、submission/rubric/attempt revision绑定；严格考试中拒绝，正式分数独立确认 | blocked-not-merged |
| material.selection.get | M07 locator版本/边界+M05外发授权；read only，普通读取不扣AI Token | blocked-not-merged |
| material.bookmark.create | M07版本及locator；本人annotation.kind=bookmark候选；禁止复制原文或计时 | blocked-not-merged |
