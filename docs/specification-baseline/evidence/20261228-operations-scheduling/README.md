# OPS-01 活动和公告预约投递、静默展示与复用

规范 89aee4c75d0fcfc61aec987359e27d28b3112d67。直父 #287 3aa31c49119bdff88a344acc721e27cc8b85ae9a。代码 c335ef4a7a02f1b53efca7990c4947821c789332。

修复活动编辑失败、定时消息漏发和定向名单外露。后台可复制草稿、选择静默展示和修改预约。后端 23 通过，PostgreSQL 专项 2 通过，前端 6 通过。

核验公告、活动发布接口、受众筛选和维护进程。过去未来发布写入 0 条，之后无人投递。活动编辑额外提交只允许创建的 activity_type。现在管理员可复制为草稿、设置生效时段、选择仅展示或同步发站内信，会员限制和新用户天数改为表单。复用现有维护周期与消息去重，按行锁串行化发布及投递，写入消息与投递状态同一事务，用户端移除名单和后台配置。维护进程需正常运行，未做大规模吞吐压测。

server 运行 python -m pytest -q -n 4 --tb=line app/tests/test_{marketing,notices,segments,13456_features,scheduled_inbox}.py，23 通过。PostgreSQL 17.12 独立 schema 下 test_scheduled_inbox.py 并发投递、暂停、撤销、清空日期、拒绝旧版本等 2 通过、1 警告，早于最后补活动条件格式校验。SQLite 和 PostgreSQL 均从 f7834a9c60bd 升级、alembic check、回退再升级并 check 通过。web 的 vitest run tests/{admin-publication,notice-popup,rich-text-13456}.test.js 首轮缺副标题时编辑失败，采用空字符串兼容后 6 通过。#287 快照 1972 success，独审 0。

单写入者 AUTH-OWNER-SINGLE-20261207。开发自测，正式独审与完整 CI 待核，严格审计仍阻断发布。未合并、部署或代签。
