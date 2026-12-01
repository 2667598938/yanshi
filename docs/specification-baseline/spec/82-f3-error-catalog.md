# F3 错误码
RFC9457 application/problem+json：type、title、status、code、trace_id、retryable、可选detail/current_revision/receipt_id/field_errors；type稳定URI待核。不得泄露凭据、正文、调用栈或真实支付原报文。HTTP状态对应错误；202受理不等于完成。批次逐项结果明确。
| code | HTTP | 恢复语义 |
|---|---:|---|
| AUTH_REQUIRED | 401 | 重新登录 |
| AUDIENCE_MISMATCH | 403 | 独立主体 |
| PERMISSION_DENIED | 403 | 动作拒绝 |
| RESOURCE_NOT_FOUND | 404 | 无权知晓统一外观 |
| STEP_UP_REQUIRED | 403 | 专门重新验证 |
| REVIEW_NOT_READY | 403 | 独审未具备 |
| FEATURE_NOT_READY | 503 | 未验收关闭 |
| VALIDATION_FAILED | 422 | 字段/互斥/schema |
| REVISION_CONFLICT | 409 | 显式裁决 |
| STATE_CONFLICT | 409 | 非法转换 |
| IDEMPOTENCY_MISMATCH | 409 | 异hash |
| IDEMPOTENCY_IN_PROGRESS | 409 | 原请求处理中 |
| PROOF_EXPIRED | 410 | 重验 |
| LAST_IDENTITY | 409 | 最后方式保护 |
| IDENTITY_CONFLICT | 409 | 不自动转移 |
| RATE_LIMITED | 429 | 遵循Retry-After |
| LEASE_LOST | 409 | 旧epoch拒绝 |
| INTERVAL_CONFLICT | 409 | 候选待裁决 |
| EXAM_DEADLINE | 409 | 截止封存 |
| ALREADY_SETTLED | 409 | 不同正式结算冲突 |
| ATTACHMENT_NOT_READY | 409 | 隔离或授权 |
| QUOTE_EXPIRED | 410 | 重新报价 |
| QUOTA_SCOPE_INSUFFICIENT | 409 | 不dispatch |
| BUDGET_EXHAUSTED | 409 | 追加授权 |
| PROPOSAL_STALE | 409 | 新hash |
| PAYMENT_UNKNOWN | 409 | 查单不盲付 |
| REFUND_NOT_ELIGIBLE | 409 | 原交易或规则不符 |
| CAPACITY_FULL | 409 | 真实容量 |
| SYNC_CURSOR_EXPIRED | 410 | 快照恢复 |
| SYNC_DEPENDENCY_FAILED | 409 | 依赖未成功 |
| SYNC_UNSUPPORTED_OPERATION | 422 | 非白名单 |
| RELEASE_BASE_CHANGED | 409 | 重验批准 |
| RELEASE_DEPENDENCY_NOT_READY | 409 | 不半激活 |
| UPSTREAM_UNKNOWN | 503 | 先核对 |
| SERVICE_UNAVAILABLE | 503 | 降级 |
| INTERNAL_ERROR | 500 | 脱敏trace |
| REQUEST_TOO_LARGE | 413 | 限额待核 |
| UNSUPPORTED_MEDIA_TYPE | 415 | 声明媒体 |
当前授权同键同hash返回原安全回执；不同请求已结算冲突。429/503可给Retry-After，但unknown不得自动重发副作用；认证防枚举不返回具体存在性，回调应答按真实签约渠道合同，未核不开放。OpenAPI列候选适用错误族，非完整逐条件证明。