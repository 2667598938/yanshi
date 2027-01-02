# 2027-01-01 · 验收清单自动化证据

本轮在 [主线 78637254](https://github.com/2667598938/yanshi/commit/786372545a53f28ac1028c20eb3ee1156de94ac3) 的独立工作树运行，只使用合成数据。使用的测试工具与本记录同一提交。[返回验收步骤](../../../acceptance-checklist.md) · [独立 SFU 复测与失败明细](sfu.md)

## 计数和判定

- 原文有 78 行含“未测”。其中 3 行是说明，T67、T70 已有记录和未覆盖范围，另有 73 行结果单列“未测”。下表按编号列 72 项的局部断言。T42 的真实邮件投递尚未测试，不能用开发投递文件证明。保留全部人工结论。
- T64–T88 优先核对了 19 个空白项。T65、T67–T70、T72 保留原有浏览器或存储证据，仍需按各自说明补验。T66 另核对 [主线容器验收](https://github.com/2667598938/yanshi/actions/runs/53043231382/job/164247518631)，未连接已部署服务。
- 不把模拟路由、测试登录、组件或浏览器尺寸当作真机。不接供应商、真实支付、真实消息或生产环境。T35、T54、T71、T102 中与当前规则不符的旧预期需要重新裁定，不能为匹配旧表开放权限。F-48 保持部分实现。
- 本表“待验”只列主要缺口。没有对应断言的其他步骤也保留未测。以下为本地子集结果，候选全量检查以 GitHub Actions 同一提交为准。

## 发布阻断 · T87 与 T107

在 [#480 合入后的主线 5826ffc6](https://github.com/2667598938/yanshi/commit/5826ffc63d9f808d617e3fd8e3e04fa2968244c9) 独立复现 [#510](https://github.com/2667598938/yanshi/issues/510)。下表资料审核快照与搜索结果仅在 SQLite 通过。PostgreSQL 17.12 隔离集群迁移至 `4ec0fdf293ac` 后，同两个用例均失败，错误为 `operator does not exist: text ->> text`。查询将文本型已批准快照用于 JSON 取值。其他库的结果、六项工具检查及常规全量 CI 均不能解除该阻断。

```bash
files=(app/tests/test_current_workflows.py app/tests/test_global_audit.py)
cases='test_resource_review_snapshot_note_and_cas or test_resource_search_filters_before_limit_and_uses_approved_version'
(cd server && python -m pytest -q "${files[@]}" -k "$cases" --tb=short)
bash server/scripts/check_postgres_room_migration.sh --runtime "${files[@]}" -k "$cases" --tb=short
```

SQLite 2 项通过、6 项未选，PostgreSQL 2 项失败、94 项未选。由后端修复后复测两库的可见版本和先过滤后限量，另须覆盖标题、简介和分类以及他人不可见的未审版本和私人备注。本轮不宣称已覆盖全部过滤组合。

## 新增接口验收

[两会话用例](../../../../tools/acceptance_task_import.py) 与[个人资料与权限用例](../../../../tools/acceptance_personal_data.py)在 SQLite 和隔离 PostgreSQL 17.12 上各通过 6 项。PostgreSQL 使用迁移后的模板，命令筛出 6 项，另有 88 项未运行。导入用例模拟历史回复，使用同一账号两套独立登录及一个无权账号，未调用在线模型。

1. T77、T78 打开隐私，拒绝跨账号读取、导入与撤销。取消后验证数据库无新增。第二会话只同步四个勾选项及各自来源，验证第五项从未入库。
2. T85 重放相同请求返回原回执，撤销后重放也不能再导入。另用已有回归验证更换选择冲突。
3. T86 在另一会话修改第一条、完成第二条。第三条分别测试修改先提交、撤销先提交、两个请求同时开始。撤销仅软删未变更项。核对保留原因、版本冲突码、数据库终态、历史及重复撤销。并发允许两种提交顺序，已确认的编辑必须保留。
4. T73 一个账号新增九所学校，修改名称、简介和顺序。第二会话确认置顶，全部删除后两会话都无记录。另一账号既看不到新增学校，原有列表也不受影响。
5. T75 第二会话读到初试、出分、复试和各自显示开关，改出分日为闰日并更新寄语，首个会话按最新版本删除。验证清空后不重建预置项，另一账号不变。
6. T36、T88 禁止管理员删除账号或修改成员目标学校及每日目标。用合成账号验证开通短备注被拒且无通知，合法开通仅新增一条会员通知，并核对操作人、对象、前后值和操作备注。首次编写用例时读取当前用户误用了写入路径，收到 405，改用已有的 GET /api/v1/auth/me 后重新执行全部六项。

在仓库根目录使用已安装测试依赖的隔离环境，无业务数据库连接或外部网络。PostgreSQL 脚本需要 Docker 及脚本锁定版本的本地镜像，运行在无网络的临时容器中。

```bash
(cd server && python -m pytest -q ../tools/acceptance_personal_data.py ../tools/acceptance_task_import.py)
bash server/scripts/check_postgres_room_migration.sh --runtime --rootdir=.. \
  ../tools/acceptance_personal_data.py ../tools/acceptance_task_import.py -k "acceptance_personal_data or acceptance_task_import" -vv --tb=short
```

## 证据索引

表中 `test_*.py` 位于 `server/app/tests/`，`*.test.js` 位于 `web/tests/`。T36、T73、T75、T77、T78、T85、T86、T88 同时使用上面的新增用例。

| 编号 | 本轮自动化覆盖 | 待验或须修订 | 测试文件 |
| --- | --- | --- | --- |
| <a id="t01"></a>T01 | 账号注册、密码登录、GitHub 已验证邮箱与票据重放 | QQ 邮件送达、GitHub 真实回调 | `test_auth.py`、`test_requested_upgrade.py`、`auth-view.test.js` |
| <a id="t02"></a>T02 | 验证码频率、重置密码 | 真实邮件及跨场景校验 | `test_preferences.py`、`test_auth.py` |
| <a id="t03"></a>T03 | 五分钟有效期和尝试上限 | 已消费找回码全流程复放 | `test_auth.py` |
| <a id="t04"></a>T04 | 刷新轮换、改密后旧令牌失效 | 重开浏览器及封禁全链路 | `test_auth.py`、`auth-restore.test.js` |
| <a id="t06"></a>T06 | 资料版本及头像异步换号 | 双真机与离线重传 | `test_preferences.py`、`avatar-auth-race.test.js` |
| <a id="t07"></a>T07 | 资料编辑虚拟形象选项 | 房间展示和失败回退 | `crud-w4-profile.test.js` |
| <a id="t08"></a>T08 | 协议按钮与需要同意的登录流程 | 各协议全文及自助注册组合 | `auth-view.test.js` |
| <a id="t24"></a>T24 | 备份预览、清缓存保留未同步任务，临时改选不扩大删除范围 | 云端删除后另一设备同步消失 | `settings-data-owner.test.js` |
| <a id="t25"></a>T25 | 公开房创建、加入及隔离 | 列表人数字段的端侧展示 | `test_rooms.py` |
| <a id="t29"></a>T29 | 申请、房主审批、未获准访问限制 | 邀请链接剪贴板和跨浏览器跳转 | `test_rooms.py`、`test_room_sharing.py` |
| <a id="t31"></a>T31 | 排行榜范围及今日和本周聚合 | 目标编辑与留言删除联动 | `test_room.py`、`test_room_scopes.py` |
| <a id="t32"></a>T32 | 踢出、解散及旧会话失效 | 房主改名与退出交互 | `test_room_position_epoch.py`、`test_room_sharing.py` |
| <a id="t33"></a>T33 | 撤权及设备生命周期 | 真实音视频双向收发、静音与系统权限 | `test_security_review_20261030.py`、`room-media-lifecycle.test.js` |
| <a id="t34"></a>T34 | 同一码并发只有一次成功 | 过期和作废邀请码 | `test_entitlements_jobs.py` |
| <a id="t35"></a>T35 | 指定到期及拒绝新发永久会员 | 现行规则已禁止新发永久，旧步骤需修订 | `test_entitlements_jobs.py` |
| <a id="t36"></a>T36 | 管理员开通会员时短备注拒绝、合法通知和审计前后值 | 其他操作类型与页面展示 | `test_current_workflows.py` |
| <a id="t37"></a>T37 | 提交 AI 申请、批准及站内消息 | 批准后的模型可用性及其他权限隔离 | `test_messages_resources.py` |
| <a id="t38"></a>T38 | 撤回、重复撤回拒绝、驳回理由及并发审核 | 跨端重新申请 | `test_entitlements_jobs.py`、`test_vip.py` |
| <a id="t39"></a>T39 | 授予及撤销 AI 权限后立即回读 | 有效 VIP 与独立授权同时存在 | `test_vip.py` |
| <a id="t40"></a>T40 | 未读数、消息分页和全部已读 | 页面可见时角标更新时间 | `test_messages_resources.py` |
| <a id="t41"></a>T41 | 邮件任务重试、记录和管理员可见性 | 外部送达及管理页面操作 | `test_entitlements_jobs.py` |
| <a id="t43"></a>T43 | 非 VIP 发布 403、VIP 提交、批准后对非 VIP 隐藏提取码并脱敏链接 | 真实页面展示 | `test_messages_resources.py` |
| <a id="t44"></a>T44 | 非 VIP 单独授予资料权限后可读完整链接，撤销后恢复脱敏 | 授予期间直接尝试发布 | `test_vip.py` |
| <a id="t46"></a>T46 | 点赞切换、编辑、收藏及删除通知 | 跨端收藏清理 | `test_messages_resources.py`、`test_community.py` |
| <a id="t50"></a>T50 | 两级评论及删除理由 | 多端通知与级联删除 | `test_community.py` |
| <a id="t51"></a>T51 | 励志投稿、图片审核与可见性 | 驳回理由长度及通知联动 | `test_phase0.py`、`test_community.py`、`test_global_audit.py` |
| <a id="t52"></a>T52 | 相册自动切换、手动暂停及目标保留 | 真机跨端恢复，当前目录已变更 | `school-hero.test.js`、`dream-wall.test.js`、`test_schools.py` |
| <a id="t53"></a>T53 | 追加相册、个人排序删除、拒用他人图片 | 第二台真机连拍与重新加载 | `test_schools.py`、`test_group_v1.py`、`school-management.test.js` |
| <a id="t54"></a>T54 | 历史凭据退役、拒绝新写入及目录界面 | 原步骤依赖已退役个人密钥，不执行真实提交 | `test_account_ai.py`、`test_ai_key_update.py`、`ai-models-search.test.js` |
| <a id="t55"></a>T55 | 首问、追问、历史及流中断状态 | 真实供应商回答 | `test_ai.py`、`ai-view.test.js`、`test_ai_key_update.py` |
| <a id="t56"></a>T56 | 默认关闭、OAuth 状态绑定和防重放 | 真实第三方登录回调 | `test_open_channels.py`、`test_account_ai.py`、`test_auth_channels_gating.py` |
| <a id="t57"></a>T57 | 短信能力、验证码用途隔离和防抢绑 | 真实短信和换号 | `test_open_channels.py`、`test_auth_channels_gating.py` |
| <a id="t58"></a>T58 | 零轮上下文、无效轮数、失败计量及额度限制 | 多轮真实供应商、界面与跨日联动 | `test_ai_budget.py` |
| <a id="t59"></a>T59 | 合成视觉输入及错题图片流程 | 真实模型接收及作答 | `test_ai_vision_tools.py`、`mistake-ai-images.test.js` |
| <a id="t60"></a>T60 | 部分上传失败、顺序、回答重试与图片跨账号拒绝 | 真实供应商链路 | `ai-view.test.js`、`test_ai_vision_tools.py` |
| <a id="t61"></a>T61 | 目录拉取失败、手填和迟到结果 | 24 小时缓存、隔离及周刷新 | `ai-models-search.test.js` |
| <a id="t62"></a>T62 | 本人任务、预估、学习记录、隔离与排序 | F-48 的完整聚合、30 天热力和问答路径 | `test_group_v1.py`、`test_ai_context_budget.py` |
| <a id="t64"></a>T64 | 移动和桌面入口、窄屏布局 | 全页面真机输入、权限、拍照和布局 | `ai-responsive.test.js`、`ai-view.test.js` |
| <a id="t66"></a>T66 | 诊断脱敏、未迁移拒绝就绪、刷新轮换，另有容器验证 | 真实 HTTPS、代理缓存与登录巡检 | `test_open_channels.py`、`test_auth.py` |
| <a id="t71"></a>T71 | 隐私、显式授权和导出接口 | 现行规则不默认共享全部历史，旧期望需修订 | `test_room_scopes.py`、`test_room_sharing.py`、`test_admin.py` |
| <a id="t73"></a>T73 | 新增九校、改名及简介、排序、清空后第二会话回读、他人列表不变 | 编辑页面联验 | `test_group_v1.py`、`test_schools.py` |
| <a id="t74"></a>T74 | 首页封面、相册切换及跳转 AI 前保护草稿 | 三张实拍上传及只带文本逐字段验证 | `school-hero.test.js`、`dream-wall.test.js`、`school-management.test.js` |
| <a id="t75"></a>T75 | 三节点同步、日期与寄语变更、删除重读、账号隔离及展示开关 | 真机首页渲染与编辑 | `test_group_v1.py`、`time-nodes-refresh.test.js`、`crud-w4-time-nodes.test.js` |
| <a id="t76"></a>T76 | 个人寄语清空和长度计数 | 随机文案和节点优先级，跟进 [#508](https://github.com/2667598938/yanshi/pull/508) | `learning-settings.test.js`、`crud-w4-time-nodes.test.js` |
| <a id="t77"></a>T77 | 预览、取消、选择、重复确认及回读 | 真实生成及跨真机操作 | `ai-view.test.js`、`test_group_v1.py`、`test_current_workflows.py` |
| <a id="t78"></a>T78 | 隐私状态、历史切换、跨账号读取、导入与撤销拒绝 | 真实模型及删除后刷新 | `test_beta_end_to_end.py`、`test_group_v1.py`、`ai-view.test.js` |
| <a id="t79"></a>T79 | 迟到目录、手填、损坏的任务 JSON 降级 | 服务商切换与真实协议 | `ai-models-search.test.js`、`test_group_v1.py`、`ai-view.test.js` |
| <a id="t80"></a>T80 | V5 时间节点恢复并入队，旧隐私字段不覆盖在线设置 | 完整 V4 文件和真实同步 | `restore.test.js` |
| <a id="t81"></a>T81 | 房间切换、在线与实际位置分离 | 双设备实际文案 | `test_current_workflows.py`、`test_room_device_presence_projection.py` |
| <a id="t82"></a>T82 | 隐私投影、统计授权和私图隔离 | 全页面显示及跨网络切换 | `test_room_device_presence_projection.py`、`test_room_scopes.py`、`test_group_incremental.py` |
| <a id="t83"></a>T83 | 双设备离场、超时、接管和旧心跳 | 真机切后台 | `test_room_device_presence_projection.py`、`test_room_position_epoch.py` |
| <a id="t84"></a>T84 | 合法草稿、无效参数和纯文本降级 | 线上模型重新生成 | `test_group_v1.py`、`test_ai_tools_p3b.py`、`ai-view.test.js` |
| <a id="t85"></a>T85 | 部分选择、原回执与更换选择冲突 | 真机交互 | `test_current_workflows.py`、`ai-view.test.js` |
| <a id="t86"></a>T86 | 两会话并发编辑与撤销、修改与完成项保留、未变化项软删及撤销确认 | 真机离线恢复 | `test_current_workflows.py`、`ai-view.test.js` |
| <a id="t87"></a>T87 | SQLite 资料审批快照、驳回、备注保护与图片访问 | PostgreSQL 搜索失败 #510，双端通知显示未测 | `test_current_workflows.py`、`test_phase0.py`、`test_global_audit.py` |
| <a id="t88"></a>T88 | 管理员删除账号及改偏好受阻，开通审计含操作人、前后值和备注 | 封禁后保留数据及其他变更类型 | `test_current_workflows.py`、`test_admin.py` |
| <a id="t99"></a>T99 | 仅已审投稿进入弹幕池 | 断网回退与防 HTML 执行 | `test_group_incremental.py`、`group-incremental.test.js` |
| <a id="t100"></a>T100 | 弹幕偏好同账号同步、个人内容隔离 | 多入口即时显示 | `group-incremental.test.js`、`test_group_incremental.py`、`test_preferences_contract.py` |
| <a id="t101"></a>T101 | 个人梦校选择和设置入口 | 所有入口键盘导航与隐私确认 | `profile-daily-goal.test.js`、`settings-onboarding-entry.test.js` |
| <a id="t102"></a>T102 | 增量游标、分页水位和私有数据排除 | 旧步骤默认共享错题与现行授权规则不符 | `test_group_incremental.py`、`group-incremental.test.js` |
| <a id="t103"></a>T103 | 分页重验权限和撤权后的历史访问 | 切后台与清空界面 | `group-incremental.test.js`、`test_group_incremental.py`、`test_room_sharing.py` |
| <a id="t104"></a>T104 | 减少动态时弹幕静态，普通模式相册手动切换 | 减少动态时相册停止轮播及切页卸载 | `group-incremental.test.js`、`school-hero.test.js` |
| <a id="t105"></a>T105 | 换号后旧读写不能污染新账号 | 完整双机离线切换 | `global-audit.test.js`、`avatar-auth-race.test.js` |
| <a id="t106"></a>T106 | 待审核配图仅作者与有权审核者可读 | 真实对象存储 | `test_global_audit.py`、`test_phase0.py` |
| <a id="t107"></a>T107 | SQLite 先按已批准版本筛选再限量 | PostgreSQL 失败 #510，页面实际搜索未测 | `test_global_audit.py` |
| <a id="t108"></a>T108 | 新建无日期、修改标题不补日期 | 跨设备回读 | `global-audit.test.js`、`task-clear-due-date.test.js` |
| <a id="t109"></a>T109 | 今日任务数和比例口径一致 | 真实页面复核 | `global-audit.test.js`、`tasks-today-count.test.js` |
| <a id="t110"></a>T110 | 完成历史按完成时间排序 | 跨端回读 | `global-audit.test.js` |
| <a id="t111"></a>T111 | 节点刷新保留未决版本 | 双真机同时编辑与裁决 | `global-audit.test.js`、`time-nodes-refresh.test.js` |
| <a id="t112"></a>T112 | 新会话和切换时旧响应不覆盖当前历史 | 真机弱网 | `ai-view.test.js` |
| <a id="t113"></a>T113 | 导入后立即切换会话仍提示并触发同步 | 真机弱网 | `ai-view.test.js` |
| <a id="t114"></a>T114 | 路由复用和旧回执失效 | 真实导航与回退 | `route-lifecycle.test.js`、`room-session-switch.test.js` |

## 复现已有回归

在隔离测试环境从仓库根目录分别运行。后端两批分别通过 306、7 项。前端 43 个文件 772 项和 2 个文件 31 项通过。测试数量包含同文件内的其他回归，不能换算成整体验收通过率。

```bash
(
  cd server
  python -m pytest -q app/tests/test_current_workflows.py \
    app/tests/test_group_v1.py \
    app/tests/test_beta_end_to_end.py \
    app/tests/test_phase0.py \
    app/tests/test_open_channels.py \
    app/tests/test_ai.py \
    app/tests/test_admin.py \
    app/tests/test_auth.py \
    app/tests/test_account_ai.py \
    app/tests/test_auth_channels_gating.py \
    app/tests/test_preferences.py \
    app/tests/test_preferences_contract.py \
    app/tests/test_group_incremental.py \
    app/tests/test_room.py \
    app/tests/test_room_device_presence_projection.py \
    app/tests/test_room_position_epoch.py \
    app/tests/test_room_scopes.py \
    app/tests/test_rooms.py \
    app/tests/test_room_sharing.py \
    app/tests/test_room_seats.py \
    app/tests/test_room_boundaries.py \
    app/tests/test_schools.py \
    app/tests/test_security_review_20261030.py \
    app/tests/test_entitlements_jobs.py \
    app/tests/test_messages_resources.py \
    app/tests/test_community.py \
    app/tests/test_global_audit.py \
    app/tests/test_ai_context_budget.py \
    app/tests/test_ai_tools_p3b.py \
    app/tests/test_ai_key_update.py \
    app/tests/test_ai_stream_reliability.py \
    app/tests/test_ai_vision_tools.py \
    app/tests/test_ai_providers_p3d.py \
    app/tests/test_requested_upgrade.py \
    app/tests/test_13456_features.py \
    app/tests/test_v3_endpoints.py
  python -m pytest -q app/tests/test_vip.py \
    app/tests/test_ai_budget.py
)
(
  cd web
  ./node_modules/.bin/vitest run tests/ai-models-search.test.js \
    tests/ai-view.test.js \
    tests/ai-settings-owner.test.js \
    tests/ai-settings-p3d.test.js \
    tests/ai-answer.test.js \
    tests/ai-stream.test.js \
    tests/ai-responsive.test.js \
    tests/ai-controls.test.js \
    tests/auth-view.test.js \
    tests/auth-restore.test.js \
    tests/auth-switch.test.js \
    tests/avatar-auth-race.test.js \
    tests/settings-data-owner.test.js \
    tests/sync-boundaries.test.js \
    tests/room-read-timeout.test.js \
    tests/room-presence-unknown.test.js \
    tests/room-media-lifecycle.test.js \
    tests/room-session-switch.test.js \
    tests/room-sharing-consent.test.js \
    tests/study-room-session.test.js \
    tests/school-management.test.js \
    tests/school-hero.test.js \
    tests/school-catalog.test.js \
    tests/schools-account-scope.test.js \
    tests/dream-wall.test.js \
    tests/learning-settings.test.js \
    tests/home-view.test.js \
    tests/profile-session.test.js \
    tests/crud-w4-profile.test.js \
    tests/crud-w4-school.test.js \
    tests/crud-w4-time-nodes.test.js \
    tests/time-nodes-refresh.test.js \
    tests/settings-onboarding-entry.test.js \
    tests/time-nodes-delete.test.js \
    tests/restore.test.js \
    tests/backup.test.js \
    tests/global-audit.test.js \
    tests/task-clear-due-date.test.js \
    tests/tasks-today-count.test.js \
    tests/resource-review.test.js \
    tests/route-lifecycle.test.js \
    tests/admin-publication.test.js \
    tests/mistake-ai-images.test.js
  ./node_modules/.bin/vitest run tests/group-incremental.test.js \
    tests/profile-daily-goal.test.js
)
```
