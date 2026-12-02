# R1-01A 最小认证闭环：本地冻结候选
## 1. 依据、批准及范围
本轮研时专属11项决策已确认，保留13渠道总体规划。A为10个既有操作，B为8个，C为4个（22总数不变）。24项原始需求逐项归属见 scope-and-requirements.json。A不是对外发布版本；只允许独立授权后的本地/隔离合成开发。保持真实注册、真实邮箱发送、Owner入口、绑定恢复及其余渠道默认关闭；不得访问旧用户、生产数据或真实商业服务。正式七卷OpenAPI、既有业务代码、旧迁移及GitHub保护未修改。

## 2. 五项缺口及修订
| 缺口 | 冻结候选 |
|---|---|
| G01 | confirm 必填 new_password；密码策略与KDF在锁前，重核后原子建号；不自动登录；协议精确集合与当前准入检查 |
| G02 | 同源Web方案：access内存、refresh HttpOnly Secure Cookie、独立CSRF、轮换；refresh body不再接受旧明文refresh_token；通过现有session.revoke完成退出 |
| G03 | purpose_tickets候选权威；挑战与验证票据、注册意图区分；凭证摘要绑定上下文及消费期限 |
| G04 | Session列表增加revision；revoke指向auth_sessions.id及CAS；login/refresh expires_at为访问令牌期限；列表expires_at为实际会话截止 |
| G05 | 单一候选锁图、共享principal守卫、受控注册政策守卫；真实PG并发测试在实施后执行，不能用结构DAG冒充数据库证明 |
十操作独立请求/响应Schema见 ten-operation-contracts.candidate.json。不是正式OpenAPI全文或可生成生产客户端的合同；需用户批准实施并按切片更新候选合同、运行验证后才合并正式规范。

## 3. 邮箱及验证码
以服务端统一规范化处理邮箱：去除外层输入空白、域名按IDNA/小写，保留local-part大小写语义；不擅自删除点、+别名或合并第三方邮箱。A仅接受语法与长度合规且适配器支持的地址；非ASCII local-part的真实投递资格待供应商核验，不按品牌限制。规范化版本固定；同一规范目标在全局标识和限流中使用一致的分域keyed digest。实际标识密钥轮换另审。
6位CSPRNG数字含前导零；TTL 300秒、60秒重发、5错误/挑战；同目标+用途滚动15分钟5错误；同目标跨用途滚动1小时5发送/24小时10发送。窗口以UTC可信时间定义 (now-window, now]，边界和时钟异常测试；网络请求重试不得再占预算。新挑战在目标守卫内替换active指针，不持目标锁反向更新旧挑战。签发是accepted，不等于delivered；unknown先核对，不盲重发。预算失败记录原子提交，不能随着返回HTTP错误被回滚。OTP仅存独立密钥HMAC绑定challenge与上下文，禁止裸SHA低熵摘要、日志或回执。合成邮件adapter瞬时传递测试值，生产启动硬拒绝；真实外部投递设计及密钥、隐私保留期限在上线前核定。共享校园网/VPN不单独永久封禁；异常风险阈值与容量待实测。用户免费。

## 4. 证明、注册与协议
256bit CSPRNG用途秘密，base64url不填充，持久化摘要；purpose、目标、挑战、intent、audience、版本及有效截止均绑定。验证成功不建号；票据消费转换与下一状态同事务。验证5min、intent 10min、step-up 5min、恢复10min均为最大TTL。按已确认草案的上游有效期约束，A采用保守 lineage_deadline=原挑战截止，后继expires_at=min(自身签发+TTL,lineage_deadline)，故注册意图有效期可能少于10min。正常消费的前序用于合法转换，不等同撤销；重放不能再产生秘密；新challenge替代或明确撤销使未完成链失效。如果产品希望核验后另给足10min，应明确变更此规则，而非悄悄延长。失败丢包必须重新验证；已建号只可在同受控证明、当前授权及允许期限内取同安全回执，不重发凭据。
当前适用的协议ID集合必须完整、去重、与不可变版本一致；确认时在共享政策守卫内核验注册仍开放及当前协议版本。先做密码NFC、弱密码检查及KDF；锁后重核输入绑定和版本。注册确认同事务创建主体、账户、身份、密码凭据、同意、意图完成、回执、AccountCreated事件。首批只实现开放注册合成策略；任何邀请/审核等未实施策略拒绝，不能绕过。赠额、会员、学习事实不在A实现；后续消费者不改变此账户事实。真实外部渠道未就绪不开放。

## 5. 密码与浏览器协议
15–128 Unicode码点，NFC后计数，不自动去空格，允许粘贴，禁已知弱/泄露密码。A弱密码名单只用版本化合成测试夹具；真实弱密码来源与安全验收前不可对外开放。Argon2id初始64MiB、t=3,p=1，独立salt及版本化PHC字符串；真实压测后核定成本和并发容量，未验不启用。KDF在事务锁前执行，设置有界队列、并发预算及失败退出；未知邮箱用受控等价验证成本，错误响应防枚举；不声称常数时间整个网络响应。不得存明文、日志、低熵裸hash。密码不使用浏览器持久存储。
候选传输选择（本轮工程细化，待实施授权接受）：同源HTTPS，opaque随机access（256bit）只内存，服务端摘要索引且每次重验session、principal、audience、auth_epoch、permission_epoch；有效期 min(now+600s, session实际截止)。不采用仅靠JWT expiry的延迟撤销。refresh随机256bit，仅Set-Cookie `__Host-yanshi-refresh; Path=/; Secure; HttpOnly; SameSite=Strict`，浏览器不从JSON读取。独立CSRF随机值 `__Host-yanshi-csrf; Path=/; Secure; SameSite=Strict`（允许脚本读取），服务端绑定当前refresh/session的摘要；提交X-CSRF-Token与Cookie一致且恒定时间比较服务端摘要，Origin与已登记同源精确相等，拒绝缺失/不符/跨站；初始登录、注册等非Cookie证明变更亦检查Origin及JSON。禁止宽松credentialed CORS；外部OAuth/跨站和原生客户端另审。Cookie属性、`Cache-Control: no-store`、Referrer-Policy与无秘密日志为真实浏览器测试要求。所有协议示例为候选，不直接修改正式OAS。

## 6. 会话生命周期
空闲7日（成功刷新/经认证有效活动更新last_activity_at；不因失败请求延长），绝对30日（首次authenticated_at起，不延长）。锁后可信时间 >= 截止即失效。auth_sessions.expires_at保存绝对截止，列表投影min(absolute,idle)，revision仅安全状态CAS不因普通活动抖动。refresh同一session/family轮换；parent唯一子，原子消费与新凭据。客户端使用同一origin跨标签页协调单飞，不能以客户端协调代替服务端并发防护；已消费refresh重放撤销该族和所属session，要求重新登录。丢包可能触发重新登录，是本候选的保守安全取舍，不返回原secret。普通单会话撤销不递增全局auth_epoch；全局失窃、恢复、禁用以后按独立合同递增。session.revoke当前会话就是正式退出，提交后清除同名Cookie；失去授权时只能清本地并标记服务端未确认，不能虚报撤销。读写、输出与撤权共享当前守卫；已合法发出字节不可撤回。所有凭据、身份、设备及会话ID分开，普通凭据不能访问Owner。

## 7. 事务、异常、证据
使用原82错误码及problem+json，拒绝信息不得暴露秘密/账户存在；未就绪503、过期410、CAS/冲突409、非法载荷422、限流429 Retry-After（不泄露账户存在）。无权限知晓对象404；缺认证401。特殊失效/重放不返原凭据。预认证幂等按purpose+target/challenge/intent作用域，确认hash采用独立密钥HMAC对确定性规范载荷（含NFC密码、协议ID排序去重、政策版本、命令目标）绑定，严禁明文；当前权限检查在回执查询前，认证前不伪造principal。精确规范编码与密钥生命周期为实现PR审阅事项。DB事实+receipt+Outbox同提交；未知真实外部结果不盲重试。A候选锁图见JSON，仅局部无环，不替代全局TX02/L16协调及双连接测试。AccountCreated/SessionRevoked沿用84原名与信封；单会话SessionRevoked携session_id与当前auth_epoch，不误增全局epoch，消费方不得将其解释为全设备登出，实际消费者后置单独复核。任何真实业务结果当前not_run。

## 8. 准入纪律
用户批准的是参数与合同研究，仍未授权实施。治理A00-05部分通过、A00-08阻断。可由Owner配置并只读核验保护及真实必要CI；若套餐无法支持，只有另行明确批准临时“本地-only”准入规则才允许启动本地合成代码，不将A00-05标记通过，不允许任何远程写、合并、部署或公开注册。原规则不得默默放宽。所有F0真实证据门按能力保留：A实施前冻结本候选技术选择与隔离范围；A验收后真实上线仍需实际邮件与可信恢复、生产依赖/风控/隐私及安全证据。
