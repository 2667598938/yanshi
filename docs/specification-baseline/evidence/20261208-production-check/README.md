# 生产环境现状核验 · 2026-12-08

核验目标：`https://duzhi.xin`（只读，未执行部署或数据操作）。

HTTP 响应见 `http.json`（SHA-256 `47d5ee969147bbbec6e6bc37302219a173c3a20c1997b52847c10b26492b5a65`）：

- `/` 200，返回 SPA HTML；
- `/health/ready` 200 `{"status":"ready"}`；
- `/api/v1/ping` 200，版本 `0.3.0`；
- `/health/version` 404 `{"code":40401,"message":"资源不存在"}`；
- `/version.json` 200 但 `content-type: text/html`，落到 SPA，未返回构建 SHA；
- `/api/v1/config/public` 返回 `registration_open: true`、`auth_password_only: false`，与当前仓库默认（内测仅密码）不同。

真实 Chromium `146.0.7680.31` 打开 `/login`：200、标题“研时 · 考研学习平台”、登录表单存在。见 `browser.json`（SHA-256 `7898b148b5c59543b6954cccb82812a9931626d9af2fed872fb427626ae3b3e7`）。

结论：生产 Web 与 API 可访问，但运行镜像早于当前 main，缺少 `/health/version` 与 `/version.json` 构建溯源；无法回读生产 `RELEASE_SHA`/镜像 digest。生产部署状态记为**未更新**，不能以 HTTP 200 视为全功能验收通过。
