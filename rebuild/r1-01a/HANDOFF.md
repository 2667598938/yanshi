# R1-01A 本地交接

spec_ref: 09e48c99d36a0751942c2e17d1e9bcd209fa4572
code_base_ref: b0d6890084e7aafdd37fdee7c362078150bdc97a
local_status: in_progress
audit_status: awaiting_review

A1：22表、246字段、30外键；字段类型/空值/默认值自动比对246/246 pass。原始manifest与ZIP成员摘要一致。真实PG17.12升级、重复执行、回滚再升级、摘要拒绝/恢复、失败事务原子性、主体归属/密码部分唯一/刷新根与继承/版本指针探针均有本地证据。

A2：五个HTTP操作已接入隔离服务；目标规范化、OTP独立HMAC、幂等发送、双层滚动预算、失败预算提交、一次性验证票据、注册意图和协议查询已实现。真实双连接屏障签发/验证测试通过。完整T01–T21逐项证据仍待补全，不标阶段完成。

A3/A4：服务候选已编写并做核心自测，未接入HTTP，不代表通过依赖准入或合同全部验收。A4存在待裁定CSRF谱系缺口，见BLOCKERS.md。
A5：not_run。
当前pytest：26 passed；这不是48项合同通过数。

环境：Python3.12.14、Docker29.9.2、PostgreSQL17.12；依赖requirements.txt，实际冻结见evidence/python-freeze.txt。网络隔离PG容器通过Unix socket连接，旧迁移证据实例已停止保留。数据库仅合成数据。

重跑（仓库根）：
.venv-a1/bin/python -m pytest rebuild/r1-01a/tests -q
python rebuild/r1-01a/tools/migrate.py up
python rebuild/r1-01a/tools/check_catalog.py

首次失败：registration-prelude-tests.txt；修复夹具清理后通过，原输出保留。
下一步：补全A2逐项验收、审阅A3候选；刷新谱系增量等待Owner裁定。
未推送、合并、部署；生产及历史治理阻断保留。
