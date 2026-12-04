# 现有研时在线闭环：候选与隔离验收

代码候选：`b86642c02008a3c4321b6be74df66a5b42257c8f`，分支 `fix/deployed-online-loop`。本批在已有运行项目的 `server/`、`web/` 上修复，没有使用独立重建模块代替现有产品。未推送、未修改 main、未发布线上。

**结论：本地在线学习闭环通过；完整容器发布验收尚未通过，不能正式切换。** 下列浏览器结果均来自全新合成账号、临时 SQLite 和本机 HTTP；手机视口模拟不代表真实手机或生产 HTTPS 验收。

## 基线与修复

远端 main 于本批再次核实为 `c9c794e099dfede2d842c67c8d9fe7280ea6caeb`。其现有产品代码与历史生产基线 `4aaa00e713c0c5e5201ff937afec19adad0bd534` 相同。

只读访问线上 `https://duzhi.xin`，首页、SW、入口 JS 和认证 JS 这四份公开文件均与 `4aaa00e7` 构建逐字节一致，见 [文件哈希](evidence/production-assets.json)。这确认了前端代码基线，**没有确认后端实际部署提交号**。此前线上健康检查 200 只证明可达，不能代替新版验收。最新 main 对应查询到的三次 Azure release workflow 均为 skipped，也不作为部署成功证据。

本批累计修复：

| 编号 | 问题 | 处理及证据 |
|---|---|---|
| LIVE-AUTH-01/02 | 启动刷新身份或读取本人资料遇到 429 被错误登出 | 前批源码 `e181a9ad8ca68e2b68f33accae8c655b6f6f5b3a`；只对 401/403 清除身份，保留临时故障的本人缓存，真实失效仍退出；详见 [前批报告](REPORT.md) |
| LIVE-SW-01 | 新 SW 接管后，旧页面无法再加载服务器已移除的旧版本 JS | `web/build/offline.js` 只从本应用保留的上一版静态缓存恢复旧 `/assets/`；不读取其他应用缓存，不缓存 API/私图；[真实浏览器跨版本结果](evidence/sw-rollout.json) |
| LIVE-SW-02 | 缓存不可用或写满会阻断成功的网络请求；健康子路径可能进入导航缓存 | 缓存失败保留正常网络响应，`/health/` 子路径全部绕过 SW；[新增回归修复前](evidence/sw-before.log) 6 失败、[修复后](evidence/sw-after.log) 8 通过 |
| LIVE-MOBILE-01 | 手机统计内容图例被时长挤成极窄竖列 | 图例不足宽度时换行，内容与时长允许分行；[修复前](evidence/mobile-before.png)、[修复后](evidence/mobile-after.png)、[桌面](evidence/desktop-after.png)；390/1280 几何与溢出检查通过 |

## 范围与逐项验收

首发按用户最新范围：密码登录 → 建任务 → 在线专注计时 → 保存查看记录 → 退出重登后仍在，配套账号隔离、手机适配、可部署和恢复回滚。已有梦想墙主图保留。轮播、完整离线计时、游客导入、新增 AI 功能列入后续，未以这些项目阻断本批。其他模块是否首发仍待确认，不自行增删。

| 编号 | 模块／功能 | 首发或后续 | 实现状态 | 验收状态 | 证据 | 还差什么 |
|---|---|---|---|---|---|---|
| O01 | 密码登录与创建任务 | 首发 | 已实现 | 通过（隔离） | [最终闭环](evidence/online-loop-final.json) | 生产 HTTPS 业务验收 |
| O02 | 专注计时、关联任务、保存记录 | 首发 | 已实现 | 通过（隔离） | 同上，真实经过 2 秒并核对服务端关联、时长 | 长时使用、真实设备后台行为 |
| O03 | 查看记录、刷新后恢复 | 首发 | 已实现 | 通过（隔离） | 同上 | 真实设备 |
| O04 | 退出重登、新空浏览器从服务端恢复 | 首发 | 已实现 | 通过（隔离） | 同上，390 主流程及 1280 新上下文 | 生产 HTTPS Cookie 路径 |
| O05 | 甲乙账号隔离 | 首发 | 已实现 | 通过（隔离） | 同上及 [恢复后复核](evidence/candidate-browser.json)；甲有记录、乙无甲记录，换回甲无乙任务 | 生产配置复核 |
| O06 | 在线闭环手机视口适配 | 首发 | 已实现 | 通过（390 模拟视口）；真实手机未跑 | [候选浏览器](evidence/candidate-browser.json)、截图 | 真实触控、软键盘、系统后台 |
| O07 | 发布后旧页面继续导航 | 首发 | 已实现 | 通过（隔离） | [跨版本 SW](evidence/sw-rollout.json)；旧页面不刷新，网络已 404 的旧 FocusView 从上一版缓存读取，导航成功 | 正式 Nginx/HTTPS 容器链路 |
| O08 | 空库升级至 head、启动 | 首发 | 已实现 | 通过（隔离 SQLite） | [夹具脚本](evidence/fixture.py)、完整后端迁移用例 | 实际部署机制再演练 |
| O09 | 一致性备份与新目录恢复 | 首发 | 已实现 | 通过（隔离 SQLite） | [61 表指纹](evidence/backup-restore.json)、[恢复后登录读取](evidence/restore-browser.json) | 真实部署卷、对象存储及独立存储验证 |
| O10 | 备份保留数量清理 | 首发运维 | 已实现 | 通过（隔离 CLI） | [连续创建 3 份保留 2 份，其他文件保留](evidence/backup-retention.json) | systemd 定时器和宿主权限未跑 |
| O11 | 旧版本代码回退后数据可读 | 首发 | 已实现 | 通过（隔离进程）；容器切换未跑 | [回退结果](evidence/rollback-browser.json)；旧前端来自完整 `4aaa00e7`，后端树相同，不执行数据库降级 | 实际旧镜像 digest 与部署回退流程 |
| O12 | 可部署镜像与代理链路 | 首发 | 已实现 | 失败（环境空间） | [API 镜像构建](evidence/api-image-build.log)、[标识](evidence/api-image-proof.json)、[Web 构建空间失败](evidence/web-image-blocked.log) | 更大磁盘隔离 runner 上构建完整镜像对并跑 Compose 冒烟 |
| L01 | 梦想墙轮播、完整离线计时、游客导入、新增 AI | 后续 | 未知 | 未跑 | 用户明确移到后续；本批未重新盘点，无相关代码变更 | 后续单列范围与验收 |

这是本批验收项台账，不是完整任务池。首发、全量的完整任务分母尚未重新确定，不据此给开发或验收百分比，也不拿测试条数充当功能完成率。生产旧版 `4aaa00e7` 独立列示，不计为新版完成。

## 测试、版本与证据边界

- 最终前端：92 文件、510 项全部通过，[原始输出](evidence/frontend-final.log)；[生产构建](evidence/frontend-build.log) 退出 0。此后只提交证据文档，未改运行代码。
- 后端首次全量：361 项中 348 通过、13 失败，[原始 JUnit](evidence/backend-initial.xml)、[输出](evidence/backend-initial.log)。失败发生在本轮镜像构建耗尽磁盘期间，附件上传返回 507 或随后缺失附件字段。
- 停止构建并清理本轮缓存后，只重跑这 13 项，全部通过：[复测 JUnit](evidence/backend-retry.xml)、[输出](evidence/backend-retry.log)。因此本版本 361 个唯一后端用例均有通过证据，**不宣称有一次“361 全量全绿”的运行**。测试与镜像构建今后应避免争抢同一小容量盘。
- 后端证据在工作区基点 `d7db26f5a51d8bf7bbbeec422af3545a8cfd1a41` 执行。它与本候选的整个 `server/` Git 树均为 `f975af29da4908e9f7ecc6a501edbce1182dee85`，不是沿用不同后端源码的通过数；[源码树与构建文件证明](evidence/source-proof.json)记录对应关系。
- 最终完整浏览器闭环和手机图例检查已对应代码候选 `b86642c02008a3c4321b6be74df66a5b42257c8f`。恢复/回退阶段的前端版本分别记录，回退检查器原 `source` 字段指后端工作区基点，证据 JSON 已明确拆成前后端来源，未改动检查结果。
- 浏览器初次脚本曾误选隐藏的桌面导航、未展开手机折叠区域；修正选择器和交互后通过。这些属于验收脚本修正，不列为产品修复。
- 证据目录内 Python/CJS 是本 Cloud 工作区的执行快照，含固定 `/workspace` 路径和仅 `example.invalid` 的合成账号，未加入生产启动流程。可读其步骤复核，不作为现有 CI 已接入浏览器测试的证明。

## 容器构建与剩余阻断

容器初次缺少 Cloud 网络受信 CA。仅在临时 Dockerfile 的依赖安装步骤以 BuildKit secret 挂载宿主公开 CA bundle，分别使用 `PIP_CERT`/`NODE_EXTRA_CA_CERTS`；未关闭 TLS 校验、未更改仓库 Dockerfile，证书未写入镜像。API 使用锁文件及哈希成功构建，本地镜像 ID 为 `sha256:a3311104a574b86f3fa35a9d541a764173cc4c30bb778b6f7eec5128e6d65a2f`；为释放空间已删除本轮标签和对应缓存，未发布镜像。

Web 镜像串行重试仍在 rootless Docker 的 VFS 层复制时耗尽约 8GB 环境磁盘。只清理了已识别属于本轮的缓存 ID、临时测试目录和本轮 API 镜像，没有使用全局 prune 或删生产卷。最终浏览器、构建与源码证据均已保留；完整 Compose 部署/恢复/回退没有标通过。

离正式上线最关键的三个阻断：

1. 核实运行服务器的后端完整 SHA、当前/上一版镜像 digest 和实际部署方式；公开前端匹配不能代替它。
2. 在容量足够的隔离 runner 构建完整镜像对，运行 `deploy/azure/ci-smoke.sh` 对应的迁移、代理、认证 Cookie、重启、卷恢复和回退检查。本机脚本只适用于真正 GitHub 临时 runner，未伪造 `GITHUB_ACTIONS` 或写本机 `/etc/yanshi`。
3. 同版本真实手机及生产式 HTTPS Cookie、软键盘和后台切换验收；当前只有 Chromium 390/1280 视口证据，线上匿名 Chromium 检查曾因环境证书信任失败。

下一项工作是第 2 项的完整容器链路验收，不再重做已通过的学习闭环。没有新公开测试地址；本机临时 HTTP 端口仅用于上述隔离测试，`https://duzhi.xin` 仍是原线上版本。

## 经确认后使用的部署／回退步骤

下面是待审核步骤，本批没有执行线上切换：

1. 读取并安全记录真实服务器现有 `/etc/yanshi/release.env` 中的 SHA、API/web digest；保留原密钥与数据卷。确认实际仍使用 `deploy/azure`，若部署方式不同先调整步骤。
2. 将获准发布的候选代码经审核进入现有发布流程；在足够空间的隔离 runner 完成完整镜像与 Compose 验收后取得两个不可变 digest。保持 `DEPLOY_ENABLED` 关闭，直至正式切换获确认。本批未推送或合并。
3. 按 `deploy/azure/README.md` 生成、校验并在新目录恢复发布前备份；检查本地图片及远端对象独立备份，安全保管原加密密钥，不把合成验收库导入生产。
4. 在正式切换获确认后，以完整候选 SHA 和已验镜像 digest 调用现有 `sudo yanshi-deploy <40位SHA> <API sha256:digest> <Web sha256:digest>`。发布脚本预检、备份、迁移、ready 后，再逐项验收登录与学习闭环。失败不假定脚本自动回滚。
5. 本候选无数据库或 API 变化。兼容回退使用步骤 1 实际记录的旧 SHA/digest 重新发布，不能凭前端匹配假设旧后端就是 `4aaa00e7`。不自动运行 Alembic downgrade。若以后引入不兼容迁移，须停写、在新卷恢复一致性备份与对象、核对恢复点后新增数据，再经确认切换。

现有部署与恢复的详细约束继续以 `deploy/azure/README.md`、`deploy/azure/deploy.sh`、`server/scripts/backup.py`、`server/scripts/restore.py` 为准。
