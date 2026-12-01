# F0 认证证据归并及身份合同候选
输入 dbe1ec5fe694b77a0b9ed638eb1b6e348b496252；仅Yanshi。2026-12-01。正式批准依据16的AUTH-D01–09、HOME-D08、OWN-D07/08/14；154总数保持。下述新设计Proposed，未运行测试。
## 证据等级与跨项目隔离
A=本仓库已登记明确批准，B=检索摘要明确项目但原文不全，C=项目归属/正文不足，X=检索命中其他项目。B/C/X不能新增Approved；仅用于候选设计及阻断。旧61将专题归为同项目不够严谨，本文件纠正，不抹除历史。
| 证据 | 等级 | 核验结果 | 处置 |
|---|---|---|---|
| AUTH-D01–09、HOME-D08、OWN-D07/08/14 | A | 16、14、18、57正式记录 | 保持 |
| AUTH-01 13渠道 | A（与14一致） | 另检索摘要明确研时，12:26:08Z | 不重复计数 |
| AUTH-02 Q1–6 | B/C | 12:32:52Z摘要：统一入口明确首次确认、任一验证渠道、默认昵称头像、公开注册可控、先建号再Passkey、默认无赠额 | 已登记显式注册不回退；额外参数需项目原文 |
| AUTH-03 Q1–6 | B/C | 12:41:15Z摘要：6位/5分钟/60秒/5错、合法邮箱风险限制、多供应商、免费、模板 | 作为候选，不将检索数值另行批准 |
| AUTH-04–05 | C | 检索短信/密码摘要，品牌上下文出现StudyWeave | 不复制供应商、国家首发、密码长度 |
| AUTH-06–07 | C | 摘要及部分原文含研序命名 | 不作新增批准；保留现有14最后方式保护、不自动转移 |
| AUTH-08–10 | C | 有确认摘要，无明确研时项目原文 | 高风险转移/无渠道恢复阻断；不冻结24h、恢复码数量 |
| AUTH-11、17 | C | 未取得明确属于研时的逐项正文 | 不猜主题、内容、批准 |
| AUTH-12–16 | X/C | 第二轮检索显示部分上下文明确研序StudyWeave | 隔离，不并入Yanshi；完整原文未取得 |
来源：本轮两次会话检索摘要及远程63份规范；没有可复核的完整原消息链接，不声称逐字确认。F0证据缺口不以再次表决其他项目来填补。若用户后续提供明确Yanshi原文再按ID/日期/仓库登记。
## 身份模型（候选）
account_id与公开profile_id、auth_identity_id、credential_id、session_id、device_id分开；手机号/邮箱是已验证标识，不以第三方邮箱相等自动认同同一主体。第三方唯一键候选 issuer+app_namespace+subject；历史解绑留受限归属证据，保留期限待法务。用户与Owner独立audience/凭据/会话；同一个真人的普通账户没有Owner权限。游客本地ID不能登录正式账户，导入经确认，不能复制支付/权限。
| 聚合 | 候选状态/转换 | 守卫/效果 |
|---|---|---|
| 注册意图 | draft→challenge_verified→confirmed→created；expired/rejected | OTP只证明渠道；确认协议和当前注册策略、唯一身份；同意快照和account原子创建；未注册登录不能暗建号 |
| 验证挑战 | issued→verified→consumed；expired/locked/revoked | 用途、主体/目标渠道、challenge、尝试预算与过期；摘要存储；核验成功不能复用消费 |
| 身份绑定 | pending→active→restricted/unlinked | 既有可信身份step-up+新渠道证明+确认；归属冲突拒绝，授权失效限制不迁移主体 |
| 换绑 | draft→verified→confirmed→applied；conflict/rejected | 同事务新绑定、旧撤销、相关会话失效；失败保留旧绑定；禁止解绑最后有效方式 |
| 用户会话 | active→revoked/expired | 账号/设备/audience/credential lineage/epoch；失窃按安全流程撤销；撤权后缓存及流失效 |
| 恢复请求 | created→delivery_pending→awaiting_proof→verified→reset_completed；expired/revoked/failed；manual_review独立 | 已有可信渠道、一次性凭证、本人设密；Owner只看进度。无可信渠道独立复核未就绪，禁止开放 |
| 账号注销 | requested→verified→restricted→erasing→completed；canceled/blocked | 独立数据权利流程，注销撤会话、停止新共享/AI；交易与法定留存分离；期限待核 |
OTP数值、密码策略、渠道顺序、Passkey首建/绑定具体流程、复核与注销期限均需研时确认及安全验收。不能以未冻结参数启用危险路径。AUTH-D09恢复流程不依赖AI、不扣Token；安全操作免费为现行基本账户权利的派生约束，专项计费边界复核时不得增加障碍。
## 关键命令及原子边界
identity.registration.confirm / identity.bind / identity.replace / identity.unlink / identity.session.revoke / identity.recovery.initiate / identity.recovery.complete / identity.deletion.request；actor服务端注入、用途证明和hash绑定、expected_revision、幂等回执。并发解绑两方式必须锁账户有效方式集合，不得各自判断另一个存在后同时删光；已注册标识竞态唯一约束；回调重放只返回原结果；凭证重放拒绝且不得创建额外会话。注册赠额由commerce消费AccountCreated一次性事件，绝不因绑定/登录/恢复重复发。
## F0门
明确Yanshi的补充专项原文/归属，登记冲突处置；独立复核资格及风险流程、真实供应商、身份威胁模型、注销留存及会话失效策略待核。基础注册/登录逻辑可先进入F1/F2候选设计；不开放无渠道恢复、跨账户身份释放或资产迁移。