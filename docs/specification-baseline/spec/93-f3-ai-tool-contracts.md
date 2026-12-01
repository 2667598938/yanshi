# F3-F AI工具注册合同（v2.7.3候选）
依据40、42、54、62、64及F3实际OpenAPI。 [机器可读工具目录](../contracts/ai-tool-registry.candidate.json)。39个工具候选；从现有HTTP合同抽取输入/读取响应并内联引用，正式写工具结果改为草稿引用。全部proposed-disabled，不等同调用能力已实现。
| tool_key | 类型 | 对应应用服务operationId | 权限范围 | 守卫 |
|---|---|---|---|---|
| user.catalog.search | read | catalog.institutions.list | public | 目录查询，不虚构覆盖 |
| user.catalog.compare | read | catalog.compare | public | 比较已发布证据，不含私人资料 |
| user.profile.get | read | profile.profiles.list | self | 仅本人档案 |
| user.profile.subjects | read | profile.subjects.list | self | 仅本人科目 |
| user.profile.target.propose | proposal | profile.target.adopt | self | 采纳目标草稿；不覆盖历史 |
| user.plans.list | read | planning.plans.list | self | 本人计划 |
| user.tasks.list | read | planning.tasks.list | self | 本人任务 |
| user.task.create.propose | proposal | planning.task.create | self | 生成任务草稿 |
| user.task.edit.propose | proposal | planning.task.edit | self | 只允许已注册字段 |
| user.task.reschedule.propose | proposal | planning.task.reschedule | self | 不改原承诺 |
| user.task.complete.propose | proposal | planning.task.complete | self | 需用户明确确认，不造时长 |
| user.task.cancel.propose | proposal | planning.task.cancel | self | 保留承诺及历史 |
| user.focus.current | read | focus.current.get | self | 读取本人状态，不授写权 |
| user.focus.history | read | focus.history.list | self | 只读来源区分的事实 |
| user.mistakes.list | read | review.mistakes.list | self | 不默认外发图文 |
| user.review.queue | read | review.queue.get | self | 不含参考答案 |
| user.mistake.capture.propose | proposal | review.entry.capture | self | 纯图/文字来源，附件授权 |
| user.exam.papers | read | exam.papers.list | self_or_authorized_public | 不提供严格模考本场答疑 |
| user.exam.attempt | read | exam.attempt.get | self | 考试状态门控及成绩权限 |
| user.exam.prepare.propose | proposal | exam.paper.create | self | 仅私人卷准备，不自动开始严格考试 |
| user.material.list | read | material.library.list | self | 仅授权资料元数据 |
| user.material.annotation.propose | proposal | material.annotation.create | self | 仅本人版本批注 |
| user.cloze.create.propose | proposal | material.card.publish | self | 草稿确认后制卡 |
| user.analytics.query | read | analytics.query | self | 统一指标及水位 |
| user.analytics.evidence | read | analytics.drilldown | self | 当前授权证据 |
| user.report.create.propose | proposal | analytics.report.create | self | 快照草稿 |
| user.rooms.list | read | social.rooms.list | authorized | 不泄露私密房存在 |
| user.room.members | read | social.room.members.list | authorized | 最小字段；隐私中/待确认真实状态 |
| user.post.propose | proposal | content.publication.create | self | 仅创建草稿，公开发布另确认 |
| user.wallet.summary | read | commerce.wallet.get | self | 范围余额不等于外部可用 |
| user.order.get | read | commerce.order.get | self | 不付款或退款 |
| user.preferences.get | read | profile.preferences.get | self | 仅可读的偏好，不外发敏感信息 |
| owner.metrics.query | read | operations.analytics.summary | delegated | 脱敏聚合及水位 |
| owner.capabilities.list | read | operations.capabilities.list | delegated | 真实就绪状态 |
| owner.config.list | read | operations.config.list | delegated | 脱敏定义，不含密钥 |
| owner.jobs.list | read | operations.jobs.list | delegated | 最小故障诊断 |
| owner.policy.propose | proposal | operations.config.draft | delegated | 仅注册配置草稿，禁止直接发布 |
| owner.release.prepare.propose | proposal | operations.release.create | delegated | 仅草稿；专门审批/MFA |
| owner.studio.propose | proposal | operations.studio.draft | delegated | 仅已注册组件、合成预览 |
## 运行边界
工具不是HTTP代理。模型只提供最小业务参数，服务端从run注入真实principal/session/audience及context grant；不允许模型指定actor/account、目标URL、Idempotency-Key或直接调用API。路径ID只是候选对象，授权与真实归属仍检查。read执行同一领域query service，输出最小授权投影及证据/水位；当前复用HTTP DTO作为结构上界，实际模型可见字段需进一步裁剪，禁止将整个后台响应外发。proposal只生成版本化草稿和差异，不调用正式写命令；用户显式确认最终hash后重验版本、权限、考试状态及依赖，调用相同应用服务并给逐组回执。禁止任意SQL/脚本/URL、付款/退款/调账、密码/MFA/身份转移、任意公开发送、直接发布Owner配置。Owner草稿仍需专门流程，草稿确认不替代MFA或复核。
工具调用持久化run_id+call_key、tool_version、input_hash；同键异hash拒绝；完整参数才验证；工具循环、超时、预算需核定，未知停用。所有主动用户AI按BILL-D01本地低档/接入模型高档计量，报价预占与单run结算，工具不独立重复扣费；Owner仅计量及成本预算；普通非AI应用服务免费。权限/外发grant在实际读取、模型外发和确认前分别核验，严格考试保护跨全部入口。
## 未覆盖工具
40的time.now、calendar.free_slots、focus.start/pause/end.propose、review.history/plan、scores.suggest、redo.plan、materials.read_selection、notes.save、owner.provider.health/policy.diff/moderation.queue等仍缺完整专用DTO或安全守卫；不将它们伪装成可用通用工具。40中广泛候选功能全部待逐项核对，当前工具目录只登记能指向已存在operationId的子集。ai_tool_versions还需权限键、read/proposal、egress、sensitivity、meter、timeout、confirmation、allowed_states等结构化字段或引用；F2不擅自改表。Registered占位的Owner配置/Studio草稿必须选定具体注册schema后验证。工具input中的任何嵌套未闭合Registered均阻断。读工具返回数据及引用不等于授权外发；删除及撤权后不得继续使用缓存。
