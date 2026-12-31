# 待裁定的具体改动

002-refresh-csrf.proposed.sql 尚未执行，不属于当前001迁移。

拟议验证顺序：先核对精确Origin、Header/Cookie一致；定位凭据后按principal/session/refresh锁序加锁；恒定时间校验该代refresh.csrf_digest；错误CSRF立即拒绝且无状态变更；有效旧代重放撤销该session及其family；有效当前代才消费和轮换。每次签发同时写入凭据代摘要与会话当前摘要，秘密仅一次返回。

必须补充：旧refresh+错误CSRF不改状态；旧refresh+对应有效旧CSRF撤销；双连接竞态；响应丢失重试；其他设备不受影响；246→247字段差异及迁移/回滚/秘密扫描。

该增量需要Owner回答本轮已提出的问题；没有答复不得把候选SQL当成批准合同。
