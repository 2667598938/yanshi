# F3-A/C 字段语义与接口闭环整改候选
基线 83d0587636eb7e22866eeac67c9df06369513daa；不改变已批准决策，不执行DDL。96原2439个出现位置保留，不以本卷少量核对替代全量映射。下表系从实际F2字段和OpenAPI请求/响应重新核对的关键路径。

| operationId | 位置 | 权威或派生来源 | 事务、权限及失败 |
|---|---|---|---|
| planning.task.reschedule | path.task_id | tasks.id（而非task_events.task_id） | 本人同档案；404隐藏私有存在 |
| planning.task.reschedule | expected_revision | tasks.revision | CAS旧值409；不改原承诺 |
| planning.task.reschedule | data.revision | tasks.revision新值 | 与事件和回执同事务 |
| focus.lease.acquire | path.session_id | focus_sessions.id | 本人、有效设备、当前会话；旧fence无权 |
| focus.lease.acquire | expected_revision | focus_sessions.revision候选；需锁会话及账号epoch | 不用lease.revision替代；接管确认须绑定旧主和目标会话 |
| focus.lease.acquire | takeover_confirmation | 受控确认凭证/摘要，F2待补 | 不接受任意字符串，未验不开放接管 |
| focus.session.finish | path.session_id | focus_sessions.id | 当前有效fence；未知记录不强行正式结算 |
| focus.session.finish | expected_revision | focus_sessions.revision | 与当前租约及有效区间核验 |
| focus.session.finish | data.state | focus_sessions.phase 与 fact.review_state 必须拆分 | 当前单state含义不明；不得把结束等同可信 |
| exam.answer.save | path.attempt_id | exam_attempts.id | 同主体、当前主写及deadline |
| exam.answer.save | path.item_id | paper_items.id | 必须属于attempt固定卷，不能跨卷 |
| exam.answer.save | response.kind/text/choice_keys/blanks | exam_answer_versions.response注册JSONB | 按题型互斥、选择键属于题目；不能用attempt.kind或paper_items.kind冒充答题载荷 |
| exam.answer.save | data.answer_id | exam_answer_versions.id | 同attempt+item分配answer_revision，服务端received_at |
| ai.run.start | data.state | ai_runs.state | 不得引用预约或活动状态；billing_state独立 |
| ai.run.start | prompt | ai_messages.body_blocks的输入表示；quote绑定hash待补 | 不仅字符串等价，固定输入、模型及授权；G04阻断 |
| ai.run.receipt | path.run_id | ai_runs.id | 从principal及audience鉴权，不依赖meter_events存在 |
| ai.run.receipt | response.run_id | usage_settlements.run_id（未结算时取已授权run.id） | 结算不存在不能伪造0或已完成 |
| ai.proposal.confirm | expected_revision | ai_proposals当前修订候选；必须与固定version_id/hash共同核验 | 具体CAS列需逐表复核；旧草稿拒绝 |
| ai.proposal.confirm | data.confirmation_id | ai_confirmations.id候选 | 正式确认回执，不意味着全部执行 |
| commerce.refund.confirm | data.refund_id | refund_requests.id | 不是refund_freezes.refund_id推断；锁原交易 |
| commerce.refund.confirm | data.state | refund_requests.state | 与冻结/渠道attempt/payment各状态独立 |
| commerce.refund.confirm | step_up_ticket | 身份域用途凭证（G01/G03未冻结） | 禁止明文回执，绑定actor、操作与有效期 |
| commerce.order.quote | amount_minor | order_quotes.payable_minor | 精确整数及币种；不能用未锁SKU当前价 |
| operations.release.publish | manifest_hash | release_bundles.manifest_hash BYTEA | 传输编码/规范摘要待核，批准/依赖/基线CAS |
| operations.config.draft | value | config_versions注册值；config_definitions.value_schema | 按键与版本核验；不开放任意JSON |
| sync.changes.pull | watermark/cursor | sync_stream_heads提交序及sync_changes.cursor受权封装 | 不是预分配seq；权限变更后重建 |

上述26行均为候选语义合同；列名存在也不意味着运行正确。标明候选或缺口的行不可直接生成实现。所有未解决的225多表歧义、435未定位和849同名候选仍保留原索引，未重算关闭数；本卷不修改96的历史统计。

## 最小接口补齐队列（不是已批准路径/已上线接口）
统一：路径/操作名候选；actor从凭据，当前ABAC及CAS；Idempotency-Key与规范hash，正式写走领域命令；响应安全回执+data；异步202非完成；错误复用82。涉及新字段先评审F2；未定义权限或注册schema关闭。以下队列均源自98中的已批准决策。

| 缺失操作候选 | 方法/路径 | 最小请求→响应 | 权威/守卫 | 决策 |
|---|---|---|---|---|
| ai.owner.conversation.create | POST /owner/ai/conversations | title? → conversation_id,branch_id | ai_conversations/branches；独立Owner主体及audience，不读用户聊天 | OWN-D10 |
| ai.owner.messages.list | GET /owner/ai/branches/{branch_id}/messages | cursor? → items,next_cursor | 当前Owner会话；最小投影 | OWN-D10 |
| ai.owner.context.authorize | POST /owner/ai/context-grants | refs, external_allowed → grant_id,epoch | Owner授权范围仅为已批准运营对象；不可读私人全文 | AI-D06,OWN-D10 |
| ai.conversations.list | GET /ai/conversations | cursor? → items,next_cursor | 普通主体；搜索/归档另合同 | AI-D07 |
| ai.memory.save | POST /ai/memory | body,consent_version → memory_id | 显式同意、可撤销，不自动保存敏感数据 | AI-D07 |
| planning.task.start | POST /tasks/{task_id}/start | expected_revision → state,revision | tasks+events，不自动启动专注 | PLAN-D02 |
| planning.task.pause | POST /tasks/{task_id}/pause | expected_revision → state,revision | 不自动暂停专注 | PLAN-D02 |
| planning.task.archive | POST /tasks/{task_id}/archive | expected_revision → revision | 归档非删除 | PLAN-D02 |
| planning.task.split.preview | POST /tasks/{task_id}/split-previews | expected_revision,parts → draft_id,hash,diff | parts具体schema待核；原obligation保留 | PLAN-D04 |
| planning.task.split.apply | POST /planning/split-previews/{draft_id}/apply | hash,expected_revision → receipt | 原承诺分母不重复，原子执行 | PLAN-D04 |
| planning.series.create | POST /planning/series | profile_id,recurrence,title → series_id,revision | 注册 recurrence 及稳定occurrence | PLAN-D05 |
| focus.fact.revise | POST /focus/sessions/{session_id}/revise | expected_revision,intervals,reason → fact_id,review_state | 新版本、重叠裁决、资格重算 | FOCUS-D05 |
| focus.fact.delete | POST /focus/sessions/{session_id}/delete | expected_revision,confirmation → receipt | 删除与撤销投影；合法保留 | FOCUS-D05 |
| review.cycle.pause/resume | POST /review/cycles/{cycle_id}/{action}（两个固定动作） | expected_revision → state | 不吞原due或轮次 | REV-D04 |
| review.history.list | GET /review/targets/{target_id}/history | cursor? → attempts,settlements | 正式与自由尝试分离 | REV-D05 |
| review.plan.preview | POST /review/plan-previews | profile_id,budget,filters → draft_id,hash | 确定性免费；正式计划另确认 | REV-D07 |
| exam.writer.takeover | POST /exam-attempts/{attempt_id}/writer-takeover | device_id,expected_revision,confirmation → write_epoch,deadline | 不延长考试；旧设备权威写拒绝 | EXM-D05 |
| exam.answer.candidate.submit | POST /exam-attempts/{attempt_id}/answer-candidates | item_id,client_key,observed_at,response,evidence → candidate_id,state | 候选独立实体待F2，不覆封存；关闭 | EXM-D05 |
| exam.answer.candidate.resolve | POST /exam-answer-candidates/{candidate_id}/resolve | expected_revision,decision → receipt | 不改原交卷；评分修订另明确 | EXM-D05 |
| exam.score.suggest | POST /exam-attempts/{attempt_id}/score-suggestions | confirmed_run_id,source_refs → proposal_id | 严格考试结束后才允许；AI已报价计量；非官方 | EXM-D03 |
| material.selection.get | POST /material-versions/{version_id}/selection | locator,context_grant_id? → authorized excerpt,source | 确定性只读免费；外发另授权，版本定位 | MAT-D02 |
| material.bookmark.create | POST /material-versions/{version_id}/bookmarks | locator → bookmark_id | 当前版本及访问权 | MAT-D02 |
| sync.snapshot.get | GET /sync/snapshots/{snapshot_id} | — → state,watermark,download_id? | 一致视图、当前权限；未验关闭 | PREF-D03 |
| social.friend.remove | POST /friends/{friendship_id}/remove | expected_revision → state | 撤权先于投影 | SOC-D01 |
| social.room.dissolve | POST /rooms/{room_id}/dissolve | expected_revision,confirmation_hash → state | 房主真实确认，私人事实不删除 | SOC-D02 |
| incentive.challenge.withdraw | POST /challenges/{version_id}/withdraw | expected_revision → state | 自愿退出不损基础功能 | SOC-D09 |
| commerce.subscription.renew_quote | POST /subscriptions/{subscription_id}/renew-quote | sku_version_id → quote_id,hash | 锁期限与承诺，支付后才顺延 | COM-D03/10 |
| commerce.subscription.cancel_renewal | POST /subscriptions/{subscription_id}/cancel-renewal | expected_revision → renewal_state | 首期手动；自动续费未验不开放；保留已付期 | COM-D10 |
| operations.release.diff | GET /owner/releases/{release_id}/diff | — → base,changes,dependency_readiness | 当前委派授权，秘密脱敏 | OWN-D06 |
| operations.work_items.list | GET /owner/work-items | state?,cursor? → items,next_cursor | 分派及领域范围 | OWN-D08 |
| profile.preference.reset | POST /me/preferences/reset | definition_ids,scope,expected_revisions → receipt | 局部重置，不清业务事实 | PREF-D02 |

这31行（pause/resume两个动作分列实现）只是优先队列，不等同完整OpenAPI。剩余目录筛选收藏、模板采用、重复例外、资料版本编辑、个人数据恢复、共学邀请/协管、运营实验和告警等由98逐项保留待补。
