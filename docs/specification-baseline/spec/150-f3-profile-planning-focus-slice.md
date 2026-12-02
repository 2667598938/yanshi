# 150 学习档案、计划和专注垂直切片合同
依据65 SM07/08/10–14，76 TX03/04及v2.7.9 L01–03/L15、v2.7.12 M01–03/M12。保持原审批及价格约束。
## 1 档案及偏好
- `study_profiles`单当前档案；切换锁账户当前集合并重验目标归属，不覆盖历史。旧档案被归档不应自动结束或重写运行专注/考试。当前时间规则由有效`time_rule_versions`选择，旧会话持有固定time_rule_id。未确定报考年份、目标或日期时为null/unknown。
- 目标根`goal_candidates.id/revision`；官方引用固定offering_version_id，个人自定义与官方证据区分。只有同账户同档案当前主目标唯一；多个备选可并存。目标变更不覆已锁定计划承诺。
- 偏好按(account,definition,scope_kind,scope_key)稳定键解析；CAS区分absent/existing，explicit=false继承标记不可物理删除。device必须归属当前主体；通知及隐私不是一般离线写。explicit=true且JSON null仅注册schema许可时有效。Owner默认只填继承位置；安全/数据权利优先。M12需核真实复合唯一、初始化并发和墓碑同步。
## 2 计划：任务状态与原承诺独立
| 命令 | 输入/前置 | 权威写入及事件 |
|---|---|---|
| task.create | 本人档案、plan/subject同档案，标题及预估合法，命令幂等 | tasks根与初始task_events同事务，TaskCreated；不增实际学习秒 |
| task.start/pause | 合法SM10边、任务CAS、活动叶 | TaskStarted/TaskPaused候选；不联动启动/暂停个人专注 |
| task.edit/reschedule | 已注册字段及当前revision；排期、截止独立 | 更新当前计划，不改original_day/locked obligation；TaskRescheduled仅真实排期变更 |
| task.complete/reopen/cancel | 合法状态及验收，当前归属、CAS | 记录历史完成或重开/取消，归档与状态独立；不将取消从旧承诺分母剔除 |
| baseline.lock | 确认hash绑定计划版本、任务集合及范围 | plan_baselines.id为根；义务稳定键；不能按空子行判断根不存在 |
| task.split.preview/apply | 预览不写叶；确认草稿版本、hash及源task/obligation/leaf版本 | M01原义务不复制，活动叶集合原子变更，先前完成证据不丢；TaskSplitApplied只实际生效后产生 |
| series.create/apply | M02日期型规则、原发生键、有限物化，显式规则版本 | 同series+原发生键唯一；已开始或历史实例保留；未开始未来实例按例外规则 |
原义务二值兑现仅当所有必要活动叶真实满足。叶部分进度独立；预估分钟只用于预算，不作为兑现权重。原承诺原始分母保持，重开/取消规则应按确定版本重算而不是擦历史。任务拆分草稿过期或活动叶变化则拒绝整组，不偷偷重新计算并执行。
## 3 专注：模式、主写权、有效事实三层
SM12 ready→running↔paused→closing→closed/discarded；SM13 leased/local_pending→lease_lost/released；SM14 pending→accepted/conflict/rejected，修订/voided保留历史。三个轴不能合并为单一运行状态。心跳只延租不累计时长；current仅镜像。接管需本人确认、旧fence失效；暂停/恢复/结束必须提交当前有效主写权。迟到和离线证据独立candidate，客户端时间不等于可信服务器观察。
结束结算在同事务确认当前租约、状态、区间、有效fact版本与指针并释放租约；关闭会话不自动完成任务。候选修订保持旧事实有效，直到新版本及受权区间原子替换；不能通过修订升级竞争资格。零已验证有效区间与未知accepted_seconds区分。区间按[start,end)，同一账户的有效事实不可重叠；跨日切片秒和等于接受总秒，时区规则锁定。奖励消费单独按稳定session资格重算，不按新fact版本重复发星光。
## 4 锁序协调与候选接口准入
延续L01/L02/L03：principal_permission→profile→plan/baseline→按稳定ID task/obligation/leaf→draft→receipt/outbox→stream_head；series在profile下固定版本与发生键；不持草稿锁跨领域执行。专注统一account focus_epoch作为账号级有效区间串行守卫候选（M03需证明覆盖所有离线裁决和正常结算）；其后 lease→session→fact→interval→candidate→receipt/outbox→stream_head。若物理上使用单独interval守卫，应在lease/session之前固定取得，禁止同时存在前后两套顺序。真实PostgreSQL锁、隔离级别及复合约束待核，不能宣布死锁自由。
任务start/pause/archive/split preview/apply、series.create、focus.fact.revise/delete、profile.preference.reset共9项独立接口在本切片继续审阅，仍不得合入正式OpenAPI。模型M01/M02/M03/M12待字段批准、唯一约束、并发、权限及正式标准验证。其他23项延后，原准入不变。
