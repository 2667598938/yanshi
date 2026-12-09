# UB-03A 浏览器验收

使用隔离 FastAPI 创建合成用户。直接访问 `/spaces` 时验证了未登录路由守卫。使用真实账号密码登录，进入空间页，采集考研轨道和考公罗盘在连续时间点的矩阵变化。390px Chromium 视口无横向溢出，系统减少动态效果会停用轨道。键盘可进入考研首页。真实首页保留梦校墙、实际考试倒计时、AI 入口和收起的今日任务，点击「开始学习」直接进入番茄钟。

[smoke.py](smoke.py) 可在同源隔离环境复跑，配置 `UNBOUND_WEB`、`ADMIN_EMAIL`、`ADMIN_PASSWORD` 与输出位置 `UNBOUND_EVIDENCE`。 [run.json](run.json) 保存实际观测，[screenshots.sha256](screenshots.sha256) 保存原图摘要。考公入口展示正式未开放状态。独立审计、真机及完整导航仍待验。
