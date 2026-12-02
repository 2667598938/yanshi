# F3→F2 M01–M13 字段级处置候选（v2.7.8）

源研时 main `f19df568d04da287dcc69a6975970c342a8dfb3d`；根据实际70–75六卷295候选实体、76事务、65状态机、104/106和独立OpenAPI复查。用户批准的是13组整改方向与独立考试候选原则，不是以下字段、规则或物理表。全部 Proposed，阻断保留；无DDL、迁移、业务代码。类型采用F2候选惯例：UUID、UTC TIMESTAMPTZ、BIGINT十进制字符串DTO、精确NUMERIC（精度待核）、BYTEA摘要（算法/编码待核）、封闭注册JSON。新增逻辑记录统一id/created_at/revision；明确业务时间另存，不把created_at当生效时间。受控跨主体引用须ABAC，不能仅以UUID或同名字段授权。

## M01 · 任务拆分、原义务与统计（TX03；SM10）
现有 tasks.parent_id、plan_obligations.weight、obligation_parts(obligation_id,task_id)、planning_drafts.payload 无法表达拆分历史及叶义务承接。推荐不使用预估分钟作为完成权重。首期原基线义务二值兑现（全部必要叶满足才兑现），部分进度可列独立完成叶数/证据，不混入已确认原承诺兑现率；精细权重待测和批准。无基线的独立任务拆分不制造新承诺。

| 权威记录 | 增量候选字段 | 类型/空值与约束 |
|---|---|---|
| planning.task_split_records（新增逻辑候选） | account_id,profile_id,source_task_id,draft_id,receipt_id | UUID必填；同归属；draft和receipt各唯一 |
| 同上 | source_task_revision | BIGINT必填；确认时CAS |
| 同上 | canonical_hash,split_at | BYTEA、TIMESTAMPTZ必填；hash绑定子项、承诺叶、源版本和已完成证据 |
| planning.obligation_parts | part_key,parent_part_id,split_record_id | TEXT必填稳定键；UUID可空，根叶与拆分来源明确；UNIQUE(obligation_id,part_key) |
| 同上 | criteria_snapshot,retired_at | TEXT可空（未知不能判已满足）；UTC可空，旧叶退役不删除 |
| planning.planning_drafts.payload | kind=task_split,source_task_id,source_revision,source_leaf_refs,parts[],criteria,source_evidence_refs | 注册结构，client_part_key去重；不接受任意完成比例 |

任务聚合锁、基线义务及有效叶按稳定ID锁；preview只持久化草稿。apply重验源任务、当前有效叶、草稿、授权及hash，原叶退役、创建剩余任务与新叶、来源记录和outbox同事务。父任务历史保留，但不再作为可完成的有效剩余工作（通过有效拆分关系门控，不新增未经批准的任务状态）；取消子项不自动兑现或删除承诺；重开或纠正会导致当前兑现投影重算，原兑现历史不抹除。旧叶证据保留，分配给新叶的证据必须互斥、不能复制时长。若缺可判定的原验收标准，先补标准或仅允许不拆分的重排。验收：重试同draft只一拆分，取消/重开不改变分母，拆分后不允许父任务再结算，已有有效专注不复制。

## M02 · 重复系列（TX03/17；SM11）
保留 recurring_series/series_versions/series_occurrences。rule_schema 注册候选：frequency=daily/weekly/monthly；interval正整数；weekly的weekdays非空唯一（工作日用明确星期集合）；monthly day_of_month 1–31；until/count互斥，可均无（由有界物化约束）；timezone绑定系列、local_time若按日期型任务可空，显式时间必须给DST策略。候选跳过不存在的月日；DST重复时刻选明确偏移或要求用户确认，DST缺失时刻采用明确跳过/移至首个有效时刻的版本策略，不能偷偷采用运行机器时区。建议先批准日期型子集，时间型策略待审；本次不确定具体窗口/上限。task_template 注册title、criteria、estimate_min（未知null）、subject_id及priority；不继承完成状态/时长/原source_ref。
新增 series_occurrences.original_local_key TEXT必填候选（若现occurrence_key足以完整编码则不重复存），series_versions.rule_schema_version BIGINT候选；唯一(series_id,occurrence_key)与稳定原发生键、版本及本地时区绑定。历史原键不随排期修改；单次、此后、全部未开始例外只改合法未来实例，先预览，已有事实保护；worker每批有限、崩溃重试同键，无无限同步生成。实际最大窗口和时间策略仍阻断。

## M03 · 专注修订、删除与竞争资格（TX04/TX16；SM14）
选择复用focus_candidates.evidence，不将手工修订伪装为新的在线观察。增量候选：supersedes_fact_id UUID nullable（普通新候选为空）；source_session_revision BIGINT nullable；source_fact_version BIGINT nullable；evidence_schema_version BIGINT required；request_hash BYTEA required；adjudicated_at TIMESTAMPTZ nullable、adjudication_receipt_id UUID nullable。证据注册结构区分manual_revision/offline/import及intervals、reason、客户端申报时间与证明引用；服务器received_at单独，未接受不出正式秒数。source_kind只能由服务端按真实来源设置。修订保护focus_sessions.revision和当前fact_version，先锁account授权/epoch、focus守卫、session、当前有效区间与候选，检查区间半开、时序、非重叠，接受新版本才原子关闭旧区间并激活新版本；旧事实在候选pending/rejected期间仍有效。实际采用旧有效证据或新候选必须有独立裁决记录，不因修改显示状态升格为在线竞争资格。删除在权威当前读门与墓碑生效后关闭有效事实，发真实voided事件；资格复核/星光冲正异步且按业务键，不双写账本。法定留存、确认票据和锁图保持阻断。

## M04 · 独立离线模考候选（TX06；SM17）
新逻辑候选 exam.exam_answer_candidates。正式 exam_answer_versions 和 exam_submissions/submission_answers 不接入候选作为可提交答案来源；用户已批准独立候选原则，具体字段如下待确认。

| 字段 | 类型及可空 | 约束 |
|---|---|---|
| id/account_id/attempt_id/item_id/device_id | UUID非空 | 真实本人设备；attempt固定卷item；复合归属校验 |
| client_op_id | TEXT非空 | 请求client_key映射；UNIQUE(attempt_id,device_id,client_op_id)，同键异hash冲突 |
| request_hash | BYTEA非空 | 规范化完整候选负载，服务端生成 |
| claimed_writer_epoch | BIGINT非空 | 申报值不是权威writer epoch |
| client_observed_at/server_received_at | TIMESTAMPTZ非空 | 客户端申报与服务端接收严格区分 |
| response/evidence_refs | 注册JSON非空 | 固定item种类的封闭答题结构；证据最小引用，禁止任意URL |
| related_answer_revision | BIGINT可空 | 仅记录观察到的正式版本，不能通过该字段改写正式答案 |
| adjudication_state | TEXT非空 | 候选pending/rejected/retained_non_strict；无promote_to_strict |
| adjudicated_at/receipt_id | TIMESTAMPTZ/UUID可空 | 终态时必须有裁决证据；唯一回执 |
| revision/created_at | BIGINT/TIMESTAMPTZ非空 | CAS和服务器创建时间 |

submit在当前主体归属及卷版本校验后保存候选；不写正式答卷、不造学习时长、不触发严格评分。resolve锁候选及attempt当前权威状态，只接受reject/retain_non_strict_evidence；历史保留范围受删除与授权政策。deadline/手工交卷/接管在线性化点竞争；已封存答案绝不被晚到候选覆盖。非严格练习或评分修订必须另走显式流程并显示来源、不可宣称严格可比。确认票据、保留周期、旧设备来源裁决及真实并发待验。

## M05 · AI上下文、外发与长期记忆（TX07/09/16）
现 ai_context_grants.scope_schema + external_allowed 与 ai_memory_items.consent_version 不能证明谁、向哪个接收方、为了什么用途同意。建议新增独立 ai.ai_consent_records 候选：id,principal_id,audience,purpose(memory_save/context_egress),policy_version,scope_hash,receiver_version_id(nullable),source_grant_id(nullable),accepted_at,revoked_at(nullable),expires_at(nullable),confirmation_receipt_id,revision；分别证明记忆保存和外发，不使用协议同意替代。scope_schema注册 purpose、refs[{kind,id,revision,field_mask}]、受权用途、时间范围和授权主体；ai_context_grants增加scope_hash/consent_ref(nullable，本地读取不必外发同意)，external_allowed仅表达授予意向，实际外发依赖当前独立证据、接收方版本、政策、权限epoch与最小字段。记忆项新增consent_ref并核对consent_version、种类及可删；不能把保存记忆等同外部模型可见。Owner principal与普通账号完全隔离，不把后台聚合数据授权延伸为私人数据；密钥、凭证、任意用户记录不进Owner AI。撤权同步门先阻断新读取/外发，已发送外部内容不承诺召回。传输边界、接收方更换、数据处理协议、过期/撤回与删除待核。

## M06 · AI评分建议绑定（TX07/09；SM17/21/23）
建议 ai_runs 使用不可变目的绑定（新增 run_purpose/purpose_schema_version/purpose_ref 注册字段候选，或独立 ai_run_purpose_bindings），包含 attempt_id、paper_version_id、submission_id、score/rubric_version_ref、evidence_refs及摘要。报价和确认必须锁同一 purpose_hash；只接受已结束严格场次或合法普通练习、真实已交付同目的Run；以现有ai_proposals/run_id及ai_proposal_items.target_ref,target_revision形成独立草稿，不能调用第二次模型来“保存建议”；不得返回模型答案到当前严格考场。草稿引用服务端核定证据，用户确认走考试成绩修订命令，锁attempt/现评分版本；不可修改原卷、正式答案或宣称AI分数是官方分。rubric schema、证据/满分边界、外发许可及计量实测阻断。

## M07 · PDF/资料定位与授权（SM18；TX17）
material_annotations.locator使用独立版本的Page/Rect/TextRange结构；建议将PDF文本提取作为派生物，新增 material.material_extraction_versions：id,material_version_id,extractor_key,extractor_version,source_content_hash,normalization_version,page_count,state,extraction_digest,object_ref(nullable),revision。文字范围使用该提取版本的Unicode码点偏移半开[start,end)，不混UTF-16索引或字节；归一化坐标矩形应满足0≤x,y且x+w≤1,y+h≤1,w,h>0；页数1起，按真实文件核验；无文本层/提取失败标unknown，不伪造原文，不自动触发付费OCR。文本选区和书签固定版本与extractor ref；新增annotation的author_account_id语义沿用account_id，允许引用已授权他人材料但不拥有原文。原内容撤权即禁止继续读取/外发；本人笔记允许按权利政策导出可拥有部分，不输出失权原文。外链不自动服务器抓取。提取器、合法来源、保留范围及真正跨主体FK/ABAC仍待核。

## M08 · 一致性快照（TX16/17；SM41）
保留data_requests及export_artifacts为流程/成品，新增 operations.sync_snapshot_bindings 候选：id,request_id(unique),account_id,device_id,stream_key,permission_epoch,committed_watermark BIGINT,scope_hash,manifest_hash(nullable直到完成),artifact_id(nullable),created_at,expires_at(nullable待批准),revision。device真实属于principal、stream为授权范围、快照内容和已提交水位同一一致性视图；不能用next_cursor直接减一代替已提交证据，不能拼多代数据。事务读取源快照，固定范围、删除epoch及水位，异步导出必须能证明同一视图（否则重新创建）。GET仅读取当前状态及受控引用，不生成下载grant；下载独立授权及期限，旧epoch拒绝；过期保留未提交队列，先重拉再逐条重验CAS。设备/多流/隔离级别与对象存储快照实测阻断。

## M09 · 好友/房间依赖授权（TX13；SM25–28）
share_grants新增 provenance_kind(independent/friendship/room_membership),provenance_ref UUID nullable,provenance_revision BIGINT nullable；独立授权无关系依赖，不因好友解除一律删除。必要时多依赖使用规范类型化依赖集合并锁关联对象，不把数组当任意授权。关系/房间当前权威状态及授权epoch作为同步门，撤销/解散在同一权威事务改状态，异步投影清理只作收尾；拒绝新读、流与媒体发布，不停止个人计时，不删历史学习事实。拉黑独立更强限制，撤除拉黑不恢复旧许可。建议解散房间先标终态拒新加入/读，再幂等按成员批次退出清理，旧连接在每次输出重验；保留真正授权独立的私有数据。大房间锁图、客户端缓存、撤权竞态、确认hash/凭证仍待验。

## M10 · 手动续费报价及履约（TX11/12；SM33/34）
选择扩展现有order_quotes而非复制价格权威：purchase_purpose TEXT候选(new_membership,renew_membership,token_pack)；target_subscription_id UUID nullable；base_term_id UUID nullable；base_subscription_revision/base_term_revision BIGINT nullable；proposed_start_at/proposed_end_at TIMESTAMPTZ nullable；anchor_snapshot JSON注册nullable；compatibility_policy_version BIGINT nullable。renew时全部必要字段非空（合法首次无term另走new），价格/条款仍以原SKU版本和quote_hash为权威。续费保护同档级原承诺和原始公历锚点，未来term相邻，报价不发额度、不是合同；创建订单锁订阅及未决订单/未来合同策略，重复报价允许但实际接受只能一个合法预约；未知付款先查单而非重复履约。真实支付后按订单唯一履约，若并发冲突或迟到付款不得直接吞款或擅改term；进入财务核对，保留原交易，按公示规则处理。月额只在对应服务月发放；基础款仅本地范围；永久旧权益不自动转换。提前窗口、预约数量、退款政策、渠道及跨等级差价待核，不擅自采用具体值。

## M11 · 未来自动续费（独立门）
首期手动续费不需要自动撤约；cancel_renewal必须区分 manual/no_mandate 与真实取消，不能返回虚构渠道成功。未来独立逻辑 commerce.auto_renew_mandates 候选：id,account_id,subscription_id,channel_id,provider_mandate_ref,consent_version,terms_hash,price_snapshot_minor,currency,sku_version_id,consented_at,state,cancel_requested_at,provider_confirmed_canceled_at,revision；provider外部引用唯一、保密、不可迁移旧授权；签约/扣款/重试及取消独立意图和核对，取消请求未确认=unknown，不截断已付期限。渠道能力、提醒、价格变更、实际法律及用户同意证据另审；本轮不批准扣款功能或具体时间。

## M12 · 偏好重置与离线（TX17；SM08相关）
复用preference_values.explicit和revision，优先不物理删除行：explicit=false表示继承，value可空或独立封闭标记（候选将value改nullable；显式值仍必须合法，布尔false不是继承）。唯一(account_id,definition_id,scope_kind,scope_key)，真实归属、default/有效值来源独立。缺行与存在revision=0不可混用；命令必须采用明确absent/exists CAS分支（候选版本参数见113），并发首次创建由唯一键保护。重置产生新revision并保留继承标记，离线旧值冲突；未获准安全/计费/权限/隐私字段不得走普通reset。批量reset按定义ID锁并逐个检查全部targets，同一组原子，任一冲突返回具体字段，不能半重置。Owner默认版本只作用继承，不覆盖显式值；设备覆盖仅安全白名单，正在进行的会话锁规则不变。

## M13 · 类型化配置发布依赖（TX15；SM38）
config_definitions新增validator_key/version、unit/bounds_ref、dependency_schema_version（或注册版本引用）；值仍权威于所属领域。release_items现config_version_id非空无法表达非配置域权威版本；建议用独立 operations.release_domain_dependencies：id,release_id,dependency_key,domain_key,ref_kind,ref_id,ref_version,ref_digest,required_capability_ref(nullable),revision；唯一(release_id,dependency_key)，typed ref服务端注册与真实版本存在校验，不复制价格/素材/模型正文。release_items仅负责config版本；两者都纳入不可变manifest_hash和领域prepared_hash。release_readiness不得以空证据标ready；批准绑定hash、环境、基线；发布再次验证当前权威依赖及撤权；回滚生成新版本，不能回滚钱包/订单/学习/墓碑。差异只返回授权脱敏字段和影响，密钥仅引用不进AI/Studio。具体跨域指针CAS、版本化验证器和就绪证明待审。

## 新增联动缺口
104的review.plan.preview缺独立adopt合同；不得借任意planning.schedule.apply的宽泛草稿执行绕开复习目标归属、唯一轮次引用和当前版本。review.cycle.resume不能悄悄重写原due；暂停是否延长排期须以策略版本预览明确。AI评分建议、续费报价和Owner发布差异仅在各自目的证据齐全才接入。以上模型建议均非冻结，下一轮需要裁决、更新F2候选字典及独立OpenAPI，不能先写迁移。
