# D-A1 实施审阅

规范提交：09e48c99d36a0751942c2e17d1e9bcd209fa4572。
代码父提交：b0d6890084e7aafdd37fdee7c362078150bdc97a。
本地范围：仅 rebuild/r1-01a/；不改基础或旧业务。

DB-A01：采用目标 __all__ 哨兵及用途行；数据库限制全局行无 active 指针，事务先锁全局行再锁用途行。创建冲突后重读。
DB-A02：采用 preauth_issue_receipts；无主体阶段禁止伪造 actor。最终注册回执在建号事务关联真实主体。
DB-A03：会话保存 CSRF 摘要；刷新凭据和 CSRF 同事务轮换，撤销清空摘要。浏览器同源协调仅作为优化。
DB-A04：身份保存 normalization_version；保留邮箱 local-part 大小写，域名 IDNA 小写。密码与邮箱 OTP 共用身份根。
DB-A05：生产保留期、密钥轮换、生产限流、KDF 容量及完整 JSON 注册仍未冻结；不据此开放生产。隔离实现的 JSON 结构必须逐操作登记；KDF 需真实压测。

数据库负责：非空、类型、主键、唯一键、组合归属外键、部分唯一和同行 CHECK。
命令事务负责：当前主体状态及 epoch、策略/协议精确集合、证明链归属及截止、目标 active 指针、跨行期限、同一 outbox/回执提交与锁顺序。

迁移策略：独立实例中的独立 yanshi_a1 schema；创建全部表与唯一键后添加外键处理循环引用。禁止关闭外键。回滚先删外键后逆序删表，不使用 CASCADE。迁移应事务化且受版本/摘要控制；重复执行只允许相同摘要。

环境：Docker 29.9.2，Python 3.12.14；PostgreSQL 17.12 镜像准备中。未完成运行验收。
local_status=in_progress；audit_status=not_run。
