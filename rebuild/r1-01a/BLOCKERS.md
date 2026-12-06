# 本轮待裁定：REFRESH-CSRF-LINEAGE

来源：规范提交 09e48c99d36a0751942c2e17d1e9bcd209fa4572，
review-archives/R1-01A-admission/spec/01-implementation-contract.md 第5、6节；
contracts/runtime-acceptance.candidate.json T37–T39；
review-archives/R1-01A-handoff/contracts/database-field-contract.candidate.json DB-A03。

要求同时满足：错误或缺失 CSRF 不改变状态；已消费 refresh 重放撤销对应会话；轮换时更新会话的当前 CSRF 摘要。

问题：只有会话当前摘要时，轮换后旧 refresh 对应的随机 CSRF 绑定已经被覆盖。仅凭 Cookie/Header 一致就撤销会话无法证明 CSRF 有效；先用当前摘要验证则无法认证旧代重放。

建议增量：refresh_credentials 新增 csrf_digest BYTEA NOT NULL，每代保存绑定摘要；会话仍保存当前摘要。字段从246变247，迁移、差异清单、负例和并发测试随之更新。生产范围不变。

已请求 Owner 裁定；未收到答复前不实施该字段增量。当前 A4 候选对已消费 refresh 返回 FEATURE_NOT_READY，不写撤销状态；该行为不满足最终合同，明确 blocked。HTTP 仅暴露 A2 五操作，未接入候选 A3/A4。

影响：T37–T39、A4 完成以及 A5 联调。A2 剩余验收可独立继续。不得将这一问题解释为 A1–A5 已完成。
