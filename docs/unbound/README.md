# Unbound 研发与交接

以现有 Vue、Pinia、Dexie、FastAPI、SQLAlchemy 工程增量推进。首个切片的规范基线及代码父提交均为 `4bb15f9aff7abf229f6b4b6b22a38c05c81e0188`。历史对照 `3236ced14bf7782e1e066acfefd1680679489e17` 是该提交的父提交。检出时工作树干净。仓库 README、已批准决策、授权台账、中央队列及协作协议继续有效。

## 工作树对账

| 文件 | 范围 |
| --- | --- |
| [routes.tsv](routes.tsv) | 基线 70 个前端路由项及新增学习空间，含别名重定向、嵌套/隐藏页、公共页、管理员页及兜底。守卫规则见 `web/src/router/access.js`。 |
| [frontend-surfaces.tsv](frontend-surfaces.tsv) | 183 个前端源文件的交互入口、模板条件、浮层线索及直接调用。通过导入层转发的调用要继续按域核对。 |
| [server-routes.tsv](server-routes.tsv) | 345 条默认隔离配置中生效的 FastAPI 路由注册项、处理函数和依赖。对象归属、额度与业务策略仍须追踪服务内校验和用例。 |
| [engineering-sources.tsv](engineering-sources.tsv) | 588 个模型、Schema、迁移、服务、测试、规范和部署文件的路径索引。 |
| [motion.md](motion.md) | 已实现品牌动效登记、关键帧和各业务域剩余验收。 |

以上清单提供代码入口。逐路由的接口联调、权限验证、异常状态与测试关联继续随切片落实。实时入口另见 `web/src/stores/liveEvents.js`、`web/src/composables/useGroupPresence.js`、`server/app/routers/events.py`、`server/app/routers/room_media.py`；同步由 `web/src/sync/`、`web/src/db/`、`server/app/routers/sync.py` 承担。

UB-01 Chromium 证据见 [run.json](evidence/brand/run.json) 和 [motion-frames.json](evidence/brand/motion-frames.json)。本地隔离 FastAPI 验证公开品牌及管理员登录；7 个视口各运行浅色和深色。连续帧记录存在慢帧，性能验收仍需长任务、内存、CPU 及实机采样。前端完整回归 754 通过、1 跳过；构建与格式检查通过。

## 候选源码与功能缺口

工作目录、Cloud 附件目录、当前聊天附件记录、远端可见 Git 历史中未找到 `Unbound_slice01_motion_source.zip`、`Unbound_slice02_focus_source.zip`、`Unbound_slice02b_tomato_corrected.zip`、`Unbound_slice03_brand_auth_source.zip`、`Unbound_slice04_space_home_source.zip`。五包的源码、README、截图、测试和运动证据均未继承。明确的设计按 Owner 本轮合同接续。

- 认证清单依据 `docs/specification-baseline/spec/14-r0-01-auth.md`。现有登录视图处理邮箱密码和验证码、手机号验证码、GitHub、微信及 QQ。其余正式渠道的实现与验收状态须对照真实能力再展示。现有隔离配置处于密码内测。
- 正式计时仍使用 `timer` 与 `stopwatch`。`server/app/routers/timer.py` 裁定主设备租约。番茄、沙漏、蜡烛、模考钟属于视觉选择。休息取已存在的休息状态。
- 现有路由无考公业务工作区、独立知识图谱和教学实验入口。后端能力、内容、业务隔离及相应权限待按正式规格核验。
- 校园素材授权、第三方认证凭据、真实商户、AI 有费用的服务商调用、真机 Safari/Android、独立审计和生产发布均须取得各自证据。

## 切片状态

| 切片 | 范围 | 状态 |
| --- | --- | --- |
| UB-01 | 默认品牌和旧缓存兼容、启动聚合、登录视觉、导航标识 | INTEGRATION_PASSED |
| UB-02 | 六种计时物件、视觉生命周期、计时业务状态接入 | INTEGRATION_PASSED |
| UB-03A | 双学习空间入口、首页优先级与原工具保留 | INTEGRATION_PASSED |
| UB-03B | 认证渠道完整呈现、全局搜索及其余导航与首页动效 | IN_PROGRESS，认证渠道状态、找回、页面搜索及首页轮播已通过隔离联调 |
| UB-04A | 统计环图、趋势插值及键盘日期入口 | INTEGRATION_PASSED |
| UB-04B | 计划、任务、统计剩余视图、梦校墙、错题、复习、模考、资料 | IN_PROGRESS，日周月排期、统计日详情、预算、日容量预览、任务与专注联动及梦校相册已通过隔离联调 |
| UB-05 | 知识区、教学、共学空间、社区、复试、调剂、AI | IN_PROGRESS，AI 旧会话续接已通过本机网关联调 |
| UB-06 | 个人设置、帐户安全、会员、奖励、营销、订单、客服 | IN_PROGRESS，订单渠道关闭态已通过隔离联调 |
| UB-07 | 管理后台、Motion Studio、端到端联调、独立审计 | IN_PROGRESS，装修审计已通过隔离联调，Motion Studio 专注目录通过运行验收 |

可按 `docs/specification-baseline/management/HANDOFF-REGISTER.json` 回读交接，再确认实际候选 SHA、远端 PR、运行证据和硬依赖。已发布运营主题沿用原 API，默认品牌切换未执行运营发布、生产部署或数据迁移。

## UB-04B 单日排期设计与验收

- 页面为 `/tasks?schedule=2028-02-29&period=day`，游客由 `/guest/tasks` 的排期日历进入日视图。用户可在原任务列表、日历和已估用时上下文中核对某天能否排下任务。
- 根据 Owner 的排期要求，显示固定事项并集、可用区间、缓冲和显式超额。交互初版采用桌面双栏及窄屏单栏，沿用共享浅深主题。按钮展开后聚焦时间输入，支持键盘添加、删除及 Esc 取消，结束早于开始时显示纠正说明。日历的选中日期由原路由恢复，临时时段在关闭、换日和刷新时清除。
- 源码为 `TaskCapacityPreview.vue`、`TaskDayLoad.vue`、`TaskWeekPlanner.vue` 和 `planningCapacity.js`。登录数据来自原同步接口 `GET /sync/records` 与原本地缓存。预算设置仍使用 `POST /sync/commands`；游客读取本机实际任务和预算。预览只在浏览器计算，固定事项和缓冲输入临时保存在当前视图。初版从零缓冲开始，避免采用未冻结的默认值。
- 性能采样实际读到 16 个不同的轨道变换值。记录中的帧间隔大多约 16.7 ms，有一次 50 ms。真机、内存、长任务、完整拖放状态及独立审计待验。正式时段入库与调度确认尚缺冻结接口。
- Chromium 通过桌面、平板及手机共七个视口，快照回读确认预览未写入同步数据。[浅色桌面 1440×900](evidence/calendar-capacity/capacity-light-1440x900.png) · [浅色手机 390×844](evidence/calendar-capacity/capacity-light-390x844.png) · [深色桌面 1440×900](evidence/calendar-capacity/capacity-dark-1440x900.png) · [原始采样](evidence/calendar-capacity/run.json)

## UB-07 Motion Studio 专注验收

- 页面为 [Motion Studio](/motion-studio.html)，从独立 Vue 入口加载。左列查找动画，右列预览物件并检查轨道、关键位置和性能，窄屏以两列目录和单列预览排列。桌面宽屏、平板和两种手机宽度沿用同一真实 SVG，支持浅色、深色以及系统和模拟的减少动态效果。
- Owner 指定的六种物件使用正式 `FocusObject.vue`。工作台在 7.2 秒播放段和 0.8 秒结算段中使用隔离时钟驱动道具，提供播放、暂停、恢复、重播、倍速、循环、逐帧及阶段切换。初版按 60 个检查位置每秒提供逐帧定位，真实采样使用浏览器的帧间隔。预览状态随刷新清除。
- 入口文件为 `web/motion-studio.html`、`web/src/motion-studio/main.js`。注册表与两轨说明见 `assets.js`。没有使用业务 Store、API 或持久化。Chromium 实测业务请求及浏览器持久化均为零。生产构建的离线任务壳通过回归。
- 2× 番茄回放测得 241 个帧间隔，平均 60.0 FPS，P95 16.8 ms，超过 25 ms 的间隔 0 次，长任务 0，JS 堆 6.5 MiB。此结果只适用于该回放和当前 Cloud Chromium。其余物件逐项性能、完整动画注册表、实际手机及独立审计尚待补齐。
- [浅色桌面 1440×900](evidence/motion-studio/studio-light-1440x900.png) · [浅色手机 390×844](evidence/motion-studio/studio-light-390x844.png) · [深色桌面 1440×900](evidence/motion-studio/studio-dark-1440x900.png) · [番茄起始帧](evidence/motion-studio/tomato-frame-800.png) · [番茄中段帧](evidence/motion-studio/tomato-frame-3800.png) · [番茄结束前帧](evidence/motion-studio/tomato-frame-6900.png) · [番茄收获帧](evidence/motion-studio/tomato-frame-7430.png) · [运行记录](evidence/motion-studio/run.json)

## UB-03B 页面与功能搜索

- 独立弹层使用正常的前端路由和当前账号的路由授权，从桌面侧栏、手机顶部或管理员导航打开。弹层在学习工作台及管理工作台呈现真实可达页面，支持按名称、路径和常用关键词查找。作用域为页面及入口，业务对象搜索仍待接入。
- 源码为 `PageSearch.vue`、`pageSearch.js`、`App.vue`、`DesktopNav.vue` 与 `AdminNav.vue`。结果从路由元数据、入口对应标题与本机权限状态派生。路由访问继续使用原守卫，游客和未完成引导的账号沿用原有入口限制。
- 可通过 Ctrl/Cmd+K 打开、方向键选中、回车导航、Esc 关闭并回到原操作。允许指针和触控直接选择。重复操作只打开一个弹层，重新打开时查询清空。导航后焦点进入主内容。实际页面资源加载失败时提示并提供一次完整导航入口。
- 遵循系统深浅主题与减少动态效果。七视口逐一核对无横向溢出。原始记录采到多帧不同的遮罩值；独立 FPS、内存、真机及审计待验。[桌面 1440×900](evidence/page-search/search-light-1440x900.png) · [手机 390×844](evidence/page-search/search-light-390x844.png) · [深色弹层 1440×900](evidence/page-search/search-dark-1440x900.png) · [运行记录](evidence/page-search/run.json)

## UB-04B 梦校墙相册

- 页面为 `/dream-wall`。用户从原院校卡片查看自己的相册，或沿用管理入口及首页指定院校参数进入。现有院校选择、考试日期、真实图像及管理操作继承原业务。初版以居中的照片浏览窗展示校园资料，手机边距缩小。全屏保留原图比例，支持 1× 到 3× 缩放及拖动。无图时保留院校信息。
- 实现文件是 `CampusAlbum.vue` 和 `DreamWallView.vue`。目录取 `GET /schools` 和按账号隔离的本地缓存。图片通过已有 `BlobImage` 和 `GET /attachments/view` 按权限加载。原上传使用 `POST /attachments/image` 及 `POST /schools/{key}/album`。本切片未调整接口及排序规则。
- 方向键、触控滑动和直达编号可切图；Esc 从全屏回到相册，再返回触发卡片。快速切图和中断后以最新图片为准。请求失败显示重试。选中照片与缩放状态随关闭或刷新清除；刷新保留 URL 指定学校。全屏暂停原梦校自动轮播。
- Chromium 在七个视口验证、实测多帧不同的全屏照片宽度，切换减少动态效果后不运行共享位移动画。触控为 Chromium 输入验证。实际手机、逐帧性能、校徽独立入场、图片编辑重排和独立审计待验。[桌面 1440×900](evidence/dream-album/album-light-1440x900.png) · [手机 390×844](evidence/dream-album/album-light-390x844.png) · [深色 1440×900](evidence/dream-album/album-dark-1440x900.png) · [运行记录](evidence/dream-album/run.json)

## UB-03B 考研首页梦校轮播

- 路由为 `/`。用户只看到自己已选梦校的照片，开始学习按钮位于现有梦校区域正下方。总体布局、倒计时、学习摘要及开始学习原有行为继续沿用。
- 图层在 `SchoolHero.vue`，首页入口在 `HomeView.vue`。真实用户资料和 `GET /schools` 决定校园相册，`BlobImage` 使用真实附件接口和本账号缓存。临时轮播位置刷新回第一张，账号或目标变化清除旧图层。离开视口、页面切到后台、系统减少动态效果及卡片获得交互焦点时不自动轮播。
- 新图完全加载后叠入，旧图退出。图片失败保留当前图并提供重试。Chromium 使用真实 FastAPI、七个视口及媒体设置。系统深色截图记录的是系统设置下的实际首页样式，整个首页的深色底色仍待完成。正式设备、高负荷性能、其余首页动效及独立审计待验。
- [桌面 1440×900](evidence/home-campus/home-campus-1440x900.png) · [手机 390×844](evidence/home-campus/home-campus-390x844.png) · [系统深色设置 1440×900](evidence/home-campus/home-campus-system-dark-1440x900.png) · [两层连续采样与真实校验](evidence/home-campus/run.json)
