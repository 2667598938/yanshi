# F3 未闭合问题与F2回查
不因F2方向批准或候选API存在而关闭R0-15/F0问题。以下是已识别缺口，不是全项目缺陷总数。
| ID | 级别 | 范围 | 阻断/处置 |
|---|---|---|---|
| G01 | P0 | 认证F0 | 专项项目归属、OTP/密码/OAuth/恢复、独审未核，关闭高危 |
| G02 | P0 | 注册schema | Registered.value占位，偏好/配置/同步/规则具体schema未闭合，禁止写入 |
| G03 | P0 | 票据 | 预认证verification_ticket/OAuth及实时ticket持久化、一次性、TTL、epoch缺完整F2合同 |
| G04 | P0 | 报价与退款 | ai_quotes缺明确canonical_request_hash/branch/context_grant关联；退款试算的原交易/hash/expiry/可退明细持久化待补 |
| G05 | P0 | 权限竞态 | 撤权与写/流/下载线性化、独审、跨主体白名单待实测 |
| G06 | P0 | 支付供应商 | 真实签约渠道验签、解密、媒体类型及回执格式未核 |
| G07 | P0 | 计量 | 分配算法、舍入、费率、活动成本、跨级及退款未核 |
| G08 | P0 | 同步 | 一致快照、cursor保留、离线白名单具体schema/依赖待核 |
| G09 | P0 | 严格考试 | 离线候选与正式答卷隔离、单主接管及参考答案权限仍缺细节 |
| G10 | P1 | 旧功能 | 投稿/功能申请、模板、编辑/归档/删除、复试/习惯及Owner子操作仍需逐页核对 |
| G11 | P1 | 合同覆盖 | 新增HTTP专门事件、状态转换、逐字段DTO来源与逐原子需求覆盖未完 |
| G12 | P1 | 性能 | 分页、保留、UTF-8/WS/SSE背压、SLO及索引锁图未测 |
| G13 | P0 | 删除灾备 | 保留期、匿名化、墓碑、对象撤权及回滚后新事实未演练 |
| G14 | P1 | 兼容 | 历史路径别名、正式OAS校验器、客户端兼容未验证 |
F2候选补充建议（不擅自改295表）：AI报价持久化canonical_request_hash、branch_id、context_grant_id及授权版本，追加预算绑定原run；退款试算独立quote版本或refund_requests.draft版本，绑定原交易和期限，不能信客户端hash或预先标冻结；预认证及WS票据单次摘要、用途、消费/撤销状态及期限；严格考试离线答卷候选与正式answer_versions隔离。先评审再改字段，不生成DDL。Owner无钱包预占，AiOwnerRunAccepted独立；AttachmentReady只实际扫描后。当前候选OpenAPI只使用显式DTO，不自动把ORM敏感字段暴露。