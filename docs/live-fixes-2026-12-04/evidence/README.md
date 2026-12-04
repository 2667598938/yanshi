# 执行证据说明

代码候选为 `b86642c02008a3c4321b6be74df66a5b42257c8f`；`source-proof.json` 保存源码树和构建文件哈希。证据文档提交不会改变该候选的运行代码。

本目录的脚本是本 Cloud 工作区执行快照，路径固定，不属于生产命令，不宣称已接入 CI。账号均为 `alpha/beta/operator@example.invalid`，密码与 JWT 材料只用于合成夹具，不是真实凭证。没有复制 SQLite、备份 ZIP、Cookie、访问令牌或真实账号数据到本目录。

执行环境：Python 3.12，`/workspace/yanshi-live-venv` 按 `server/requirements.lock` 使用 `--require-hashes` 安装且 `pip check` 通过；Node 24.22.3，`npm ci` 使用现有前端锁文件；系统 Chromium 与工作区既有 Playwright 工具包。物理手机、真实用户、真实邮件及模型调用未参与。

执行顺序与关键命令：

1. `cd server && /workspace/yanshi-live-venv/bin/python -m pytest -q --basetemp=/tmp/yanshi-live-backend-run-20261204 --junitxml=/tmp/yanshi-live-backend.xml`。本环境执行 TestClient/本机 HTTP 检查时需允许本机网络；首次限制网络的运行停滞并终止，没有算通过。正式全量输出保留于 `backend-initial.*`。
2. 全量期间镜像构建耗尽磁盘，13 项附件相关用例失败。停止构建、释放本轮资源后，从 JUnit 提取这 13 个 nodeid 原样复测，输出 `backend-retry.*`。没有把 13 条加到 361 分母里，也未掩盖全量失败。
3. `cd web && npm test`、`npm run build`：对应 `frontend-final.log`、`frontend-build.log`。新增 SW 用例先在旧实现执行，再修复，保留 `sw-before.log` 和 `sw-after.log`。
4. `fixture.py` 使用现有 Alembic 从空库升级，创建全新临时目录及两个合成成员，绑定 `127.0.0.1:3100`。现有 `create_app()` 加载真实业务接口，末尾挂载前端生产构建以验证同源链路；不代表生产 Nginx 配置已运行。
5. `online-loop.cjs` 通过真实浏览器界面建任务、计时、保存和查看，另以真实 API 核对记录关联及归属；退出重登、甲乙切换、全新上下文恢复。最终结果为 `online-loop-final.json`。
6. `backup-drill.py` 调用已有备份和恢复服务，在新目录校验 61 张表的数量及行指纹；运行 `restore-runtime.py` 在 3101 启动恢复库，再用 `restore-check.cjs` 登录、读记录、检查归属。备份 CLI 额外连续创建 3 份、`--keep 2`，验证其他文件保留；结果为 `backup-retention.json`。此批没有合成数据库中的附件对象，后端既有备份测试另覆盖本地图片及损坏包拒绝。
7. 将 `git archive 4aaa00e713c0c5e5201ff937afec19adad0bd534 web` 解到独立临时目录，按相同锁文件环境构建；以 `SYNTHETIC_WEB_DIST` 选择该旧构建重启隔离恢复进程，验证登录、记录、隔离。该旧版与候选后端 Git 树相同，不执行数据库降级。`rollback-browser.json` 已显式区分前后端来源；原检查器硬编码的 `source` 仅表示后端工作区基点。
8. `candidate-check.cjs` 再使用候选构建检查恢复库及 390/1280 图例布局，结果及截图记录在 `candidate-browser.json`、`mobile-after.png`、`desktop-after.png`。最终检查使用当前候选 SHA。
9. `sw-rollout.cjs` 创建临时 3102 静态服务器，API 只代理至上述合成 3100；在同一浏览器页中从旧构建切到新构建，更新真实 SW 后点击旧页面的可见手机导航。服务器已移除旧 FocusView 文件并实际返回 404，浏览器从保留缓存返回完全相同字节，专注页可用。`sw-rollout.json` 是结果。脚本结束即关闭服务器。

镜像：初次构建因容器不信任 Cloud 网络 CA 失败；临时 Dockerfile 只在安装步骤以 BuildKit secret 挂载 `/etc/ssl/certs/ca-certificates.crt`，设 `PIP_CERT` 或 `NODE_EXTRA_CA_CERTS`，没有关闭 TLS 校验。API 锁文件镜像构建成功，证据为 `api-image-*`。Web 容器安装完成后复制下一 VFS 层仍耗尽磁盘，见 `web-image-blocked.log`。没有假装 GitHub runner 运行 `ci-smoke.sh`。

完成测试后，仅清理本轮已完成的 pytest 临时目录、本轮 npm/pip 缓存、本轮 API 镜像和从本轮构建日志确定的缓存 ID。未使用 Docker 全局 prune、未删除其他工作区或生产数据。

日志只做了行尾空白规范化，截图与测试结果未改写。`SHA256SUMS` 用于核对本目录交付文件，非发布签名。
