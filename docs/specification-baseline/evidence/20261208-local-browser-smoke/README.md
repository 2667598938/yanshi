# 本地全栈浏览器冒烟 · 2026-12-08

基线提交：`31456788`。后端以 SQLite 运行 `alembic upgrade head` + `python -m app.seed` 后启动，前端 `vite` 代理 `/api` 到本地 FastAPI。

真实 Chromium `146.0.7680.31` 验收：

- 管理员账号从 `/login` 提交后进入 `/admin`，管理概览与管理导航渲染；
- 独立游客上下文进入 `/guest/tasks`（390×844），新建“验收-游客本机任务”，保存后刷新页面任务仍在（IndexedDB 持久化）；
- 控制台唯一错误是启动时 `/api/v1/auth/refresh` 返回 401（未登录访客的预期探测），无其他错误。

结果见 `run.json`，SHA-256 `6aced2fdd96ae193d7dfa8952c1698de1b3f4e4f89cdcb258bb8275a707f4ace`。

复跑脚本见 `smoke.py`，管理员密码从 `YANSHI_ADMIN_PASSWORD` 读取；不得把真实密码写入仓库或证据。
