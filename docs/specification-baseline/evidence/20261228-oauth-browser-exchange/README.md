# AUTH-10 第三方登录票据绑定与 GitHub 显式确认

规范 89aee4c75d0fcfc61aec987359e27d28b3112d67。直父 #286 b32e1b84b5ee57bb6a160f792a8bd391cc5fafe8。代码 f47c35e2d57a6545d342d6783986e7f7784cd6ca。

浏览器回跳不提前签发会话，GitHub 首次关联同邮箱账号须明确确认并验证原密码。后端和前端专项各 49 通过，隔离 PostgreSQL 2 通过，外部 OAuth 未验。

按 AUTH-D03、AUTH-T15 与规范 14 做增量修正。原测试允许 GitHub 仅凭邮箱自动绑定同名管理员，现改为验证拒绝自动绑定，并另验明确同意和原账号密码。已绑定按第三方标识登录，不将邮箱当唯一身份证明。浏览器授权结果保留两分钟，片段与 HttpOnly 凭证配对，临时加密存储不保存 access 或 refresh。交换时复核渠道、应用、账号版本、绑定及状态。授权取消、异常时可改用其他方式，保留既有 JSON 回调兼容和总开关。回退需先关第三方入口、等待在途失效，禁止恢复邮箱自动合并。

server 下 python -m pytest -n 4 -q --tb=short app/tests/test_{oauth_browser,open_channels,auth,auth_channels_gating,requested_upgrade,password_only,account_ai}.py 49 通过、5 警告。PostgreSQL 17.12 独立 schema 夹具断言方言，test_oauth_browser.py 2 通过、1 警告，含并发一次交换、异浏览器拒绝、注册与撤权。web 下 vitest run tests/auth*.test.js 49 通过。无真实外部授权。独立 Owner 身份、强制 MFA、第三方历史标识的应用隔离及外部审核仍需单独验收。#286 任务快照 1971 success，正式评审 0，前批 PostgreSQL 指定资金并发补测 2 通过。

单写入者 AUTH-OWNER-SINGLE-20261207。开发自测，正式独审与完整 CI 待核，严格审计仍阻断发布。未合并、部署或代签。
