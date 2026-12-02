# 153 AI工具及Owner配置本地专项核定

保留62项工具全部禁用，44配置及18权益未批准数值。本轮实际修改三项独立工具DTO候选，其他59项只做结构检查和准入复核，不声称语义闭合。七专用服务仍无实际实现。

| 工具 | 具体修改 |
| --- | --- |
| owner.moderation.queue | cursor/next_cursor only runtime-held pagination context; never model-visible. Owner role and purpose-scoped queue; no raw reports. |
| user.goals.get | goal_ref=goal_candidates.id; goal_revision=goal_candidates.revision (mutable CAS not immutable version); evidence_state from fixed offering evidence or explicitly self_reported/unknown. Never study_profiles.revision. |
| user.mistake.edit.propose | Reject empty selected_fields; null note explicit clear only if allowed; tag IDs owned by same account/profile; no effective change returns no-op, never fake revision. |

重点11项当前切片配置：focus.environment.catalog、focus.environment.mix、focus.lease.policy、focus.mode.policy、identity.challenge.limits、identity.provider.availability、identity.registration.policy、planning.schedule.policy、planning.template.selection、profile.onboarding.flow、profile.preference.defaults。验证器须实现域内真实验证；注册schema不替代身份策略、合法容量、实际可用渠道或发布依赖。Owner可调未来规则但不能倒改已售承诺；本地赠额与通用购买额度分开，用户AI计量一次，Owner仅计量。

其余配置及18权益保留逐项v2.7.12语义和准入门。
