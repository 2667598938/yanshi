# R0-15 认证专项证据及旧功能保留登记
状态：补充证据与待核对清单；不增加16正式决策计数。输入commit 868afe2117f266dd7785f300695e05cac7084c14。不把其他项目或助手候选当Owner确认。
## 认证专项交叉核验
从同项目此前会话检索到用户确认摘要（2026-12-01）；检索返回摘要而非全部逐字原文，因此仅记录可直接支持的规则，保留待逐条核对状态。AUTH-xx是另一轮专题编号，不能与AUTH-Dxx混用。不得依据缺失内容推断。
| 专题 | 检索证据摘要 | 处置 |
|---|---|---|
| AUTH-01 | 13种认证渠道含邮箱/手机号验证码及密码、微信QQ抖音GoogleMicrosoftAppleGitHub微博Passkey | 与14渠道一致；分批实际验收 |
| AUTH-02 | 统一登录注册，首次注册明确确认，任一已验证渠道，默认昵称头像，公开注册可邀请码/暂停，先有账户后Passkey，默认无Token赠送且Owner可配置 | 修正AUTH-D04自动建号语义：快捷流程不得省略确认；赠额非默认强制 |
| AUTH-03 | 邮箱6位OTP、5分钟、60秒重发、最多5错，安全范围可调；合法邮箱风险限制、多供应商首期一家、用户免费、Owner受控中英文模板 | 参数为明确专项选择，实际供应商与安全测试待核；不向钱包收费 |
| AUTH-04 | 国际兼容、+86先行，同OTP参数，多供应商/阿里PNVS优先、平台承担预算、高风险限制及预审模板 | 接入候选待真实资质/接口及完整条目核验 |
| AUTH-05 | 可选密码、15–128字符、泄漏重置；普通修改退出其他设备、安全重置全退，可移除、Owner受控 | 原文细节未完整返回，不另发明遗漏条目 |
| AUTH-06 | 每第三方平台最多一绑定，已有可信方式+新授权+本人确认；冲突阻止，不自动转移/合并；资料默认保留；失效保留归属并限制；Owner不代绑，免费 | 对象级唯一与双重验证 |
| AUTH-07 | 验证保留可信方式自助解绑，不解除最后有效方式；撤目标/未知来源会话，失窃全退；本地解绑与外部撤销分离；原子换绑，失败保留；历史关联进AUTH-08，Owner仅受控治理，免费 | 解绑、撤销、会话三独立状态 |
| AUTH-08 | 空账户受控归并、双账号分别核验授权、本人选主账户；有资产不自动合并、学习数据不自动迁移；历史关联受控释放；高风险独立审批、24h冷静期、通知及重验，免费 | 单Owner无法独审则不得开放该高风险路径 |
| AUTH-09 | 可信渠道自助恢复、可选10枚一次性恢复码、重置后失效；全渠道丢失可信证据+独审，弱证据不单独证明；高风险至少24h、通知重验、撤旧会话及恢复授权，Owner不得自审，免费 | 18/56不能用单人分时复核替代明确独立审核 |
| AUTH-10 | 检索确认存在8项；一个登录邮箱+手机号均可选，原/新可信方式核验、MFA、原子换绑；旧渠道丢失升级核验 | 其余原文缺失，不编造 |
| AUTH-11–14 | 检索摘要显示存在确认记录，但未返回逐项决定正文 | 不按助手提案入库，需原文对照 |
| AUTH-15–16 | 未取得完整用户批准正文；检索结果存在范围差异 | 保持待核验，不声称已批准或否认实际曾确认 |
此处只作已知安全约束和工程阻断，完整专项决策登记须核实原文、适用项目、批准编号及与16重合关系，再由可审计方式合并。不能重复计数。既有产品数据权利免费、身份不强制手机、Owner MFA继续有效。
## 旧功能保留及缺口
按远程树中的旧视图和路由检查；重点源码实际补读，未全面运行。保留产品能力不等于复刻旧UI或旧安全规则。
| ID | 旧模块/证据 | 归属与处理 |
|---|---|---|
| LEG-01 | HomeView/SchoolHero；191–194及50–88 | R1保留首页校园风景轮播与收起/切换；梦校墙独立 |
| LEG-02 | FocusView、TasksView、SubjectManage、StatsView、OverviewBoardView | 核心功能保留；全功能总览板可作统一工具入口候选，不复制统计 |
| LEG-03 | Mistakes、MistakeEdit、ErrorTypes；error_types.py:28–69 | 错题、图片、用户自定义错因分类保留；改名/删除引用迁移待详细设计 |
| LEG-04 | Papers、Retest、Cloze、Resources及ResourceReview | 任意复刷、模考、背诵、资料与审批，按33–35独立版本；不做教学库 |
| LEG-05 | Rooms、Room、GroupLearning、Posts、PostDetail、Messages | 文字共学/好友/分享/消息保留；状态必显且隐私保护；媒体另门 |
| LEG-06 | group.py:82–86；group_admission.py:13–18 | 旧全站共享小组明确410退役，不重新开放；旧关系不得自动扩大授权，迁移需本人同意 |
| LEG-07 | inspirations.py:45/56/71/81/120/142/193/227 | 旧“大雪深埋”有投稿、本人记录、撤回、审核、下架、公开轮播及弹幕入口。现有52内容库未完整说明投稿流程，候选保留受控投稿/审核/展示；弹幕视觉是否保留待核对，不强制动效 |
| LEG-08 | RequestsView.vue:86–104，旧VIP免审核 | 保留功能申请/反馈/进度候选，统一客服/功能资格；VIP不能绕过内容/安全审批，旧免审不照搬 |
| LEG-09 | VipView、VipRedeem、AiSettings、AiView | 保留会员/兑换/AI使用价值；替换BYOK主链、次数及无限VIP，历史永久承诺核验 |
| LEG-10 | DreamWall、TimeNodes、Admission、Me、LearningSettings、SettingsCategory | 保留愿景、时间、复试调剂及设置；不固定日期、评分、默认目标 |
| LEG-11 | AdminView、AdminOperations、SchoolAdmin、EmailJobs、PhoneSettings、Auth | 保留合法运营、渠道任务、用户管理、恢复及认证；统一Owner，不直接改密码 |
| LEG-12 | DisclaimerView、Onboarding、Rewards | 保留协议/引导及星光独立账本，明确版本、确认与不重复发奖 |
完整旧功能矩阵须逐路由、组件、业务操作、历史数据及权限对照；本表为第一轮保留清单，遗漏未识别不等于批准删除。

## 旧视图逐项追踪（输入树清单级，非行为全量审计）
| 旧页面 | 对应领域/工作区 | 处置 |
|---|---|---|
| AdminOperationsView | 54–56 W13/W14/W15 | 替换为发布、运行及审计工作流 |
| AdminView | 54 W02/W07/W08/W11 | 按领域分拆，不保留万能大表单 |
| AdmissionView | 52 PREF-U11 | 保留复试调剂辅助，真实规则和个人状态 |
| AiSettingsView | 39–42；54 W06 | 保留模型选择和偏好；移除首发BYOK依赖 |
| AiView | 39–42 | 保留并升级为独立/全局/上下文AI |
| ClozeView | 34–35 | 复用复习引擎，任意卡组 |
| DisclaimerView | 14、51、56 | 保留条款/隐私及版本确认 |
| DreamWallView | 52 | 私人愿景，首页轮播另保留 |
| EmailJobsView | 56 W11/W14 | 渠道任务、重试及审计 |
| ErrorTypesView | 30–32 | 私人错因分类，引用修订 |
| FocusView | 26–29 | 计时模式、声音、后台恢复 |
| GroupLearningView | 43–44 | 房间共享投影；不恢复退役全站小组 |
| HomeView | 17、55 | 行动优先及校园轮播 |
| LearningSettingsView | 51 | 分层偏好 |
| MeView | 51、53 | 私人工作台、统一统计 |
| MessagesView | 44 | 消息/通知独立 |
| MistakeEditView | 30 | 图文/原题/草稿版本 |
| MistakesView | 30–32 | 私人错题及正式复习 |
| OnboardingView | 15 | 可跳过/恢复/模板 |
| OverviewBoardView | 17、53 | 总览入口候选，统一数据投影 |
| PapersView | 33–35 | 任意考试尝试 |
| PhoneSettingsView | 14、61 | 受控联系方式与认证 |
| PostDetailView | 44 | 授权内容、评论、治理 |
| PostsView | 44 | 学习社区 |
| RequestsView | 54 W11 | 功能请求/工单候选，不继承VIP免审 |
| ResourceDetailView | 34 | 权限、私人及公共版本 |
| ResourceEditView | 34 | 私人资料和投稿 |
| ResourceReviewView | 34、44、54 W10 | 审核与撤回 |
| ResourcesView | 34 | 搜索、收藏、资料 |
| RetestView | 33、52 | 复刷不限两次 |
| RewardsView | 45 | 星光账本与个人奖励 |
| RoomView | 43–46 | 房间、在线状态、计时、隐私 |
| RoomsView | 43–46 | 房间发现及准入 |
| SchoolAdminView | 20–22、54 W04 | 招生目录、来源、审核 |
| SettingsCategoryView | 51 | 设置分域、数据权利 |
| StatsView | 36–38 | 统一指标及快照 |
| SubjectManageView | 20–21、23 | 科目/标签/个人分类 |
| TasksView | 23–25 | 计划与任务 |
| TimeNodesView | 52 | 版本节点和倒计时 |
| VipRedeemView | 47–50 | 独立兑换、历史权益 |
| VipView | 47–50 | 等级权益及范围Token |
| auth/AuthView | 14、61 | 统一登录注册、显式首次确认 |
42个旧视图均已在清单级映射。待进一步逐组件/按钮/状态/API/数据迁移确认，不能将此表当作完整旧功能无遗漏证明。
