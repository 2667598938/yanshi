# 128 发布与回滚事件扇出合同（候选）

现行ReleaseActivated v1 payload仅release_id、manifest_hash；ReleaseRolledBack v1为aggregate_ref/revision/change_kind通用占位。禁止在未冻结版本的情况下把两种v1视为等价新事件。建议新增v2专门payload（保持历史v1读者及隔离未知版本），显式给出实际新激活release_id、previous_release_id、environment、scope_key、generation及不可变dispatch_plan_hash；回滚另保留rollback_target_id，目标旧版本不等于新release。摘要编码、规范化、保留期仍待核，Schema仅非空字符串不声称加密验证。

## 注册与原子边界
1. 校验阶段读取类型化领域依赖及已批准的消费者版本；为每个dependency_key生成有限分发计划。未知consumer、重复组合、跨环境、未就绪依赖直接拒绝，不允许运行时任意订阅或URL。
2. 发布阶段锁scope、base及active pointer，重验审批hash、manifest/plan digest、依赖就绪；新pointer generation、真实激活事件、不可变计划引用同事务提交。异步刷新不能用来假装安全依赖已就绪。回滚同样新版本、新generation。
3. 两种事件使用同一固定候选消费者 operations.release.refresh_dispatch。按事件ID传输去重；按release_id+manifest_hash+dependency_key+consumer_key保证业务效果唯一。不同事件指向同一次激活也不重复创建任务。计划内consumer_version固定，不能用最新版本隐式替换。
4. 按环境及scope复查active pointer。过期generation仅记跳过；如果已开始的旧刷新晚于新版本完成，写入须CAS/隔离版本，不能覆盖新投影；刷新失败保留告警及重试意图，不能直接把active指针改回旧版。权限门与商业事实不依赖缓存更新。
5. EventConsumed仅观测，不由消费回执递归产生新业务事件。未知schema/缺计划/摘要错隔离核对；外部副作用未知先查证。登记任务与Inbox同事务，具体实体及F2锁图后续审批；没有真实consumer注册或运行测试。

两个未绑定fanout关系现有固定分发器候选和消息结构；**仍未关闭阻断**，不得把字符串登记当作运行能力。具体域消费者版本、投影水位、回放兼容、CAS和失败恢复均待验。
