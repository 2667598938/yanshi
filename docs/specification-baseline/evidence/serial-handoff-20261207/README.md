# 2026-12-07 单执行者研发检查点

规范与代码父基线均为 `591ad256a69d0e30e276ba58f1b125934fd6bc49`。测试运行在临时 Cloud Linux x86_64 环境。旧分支和草稿保留，远端分支回读与表中候选一致。

| 任务 | 固定候选 | 证据 |
|---|---|---|
| 4C-GOV-001 协作迁移和队列 | `2b4358a9dc8446f1e853e796cdcefeae93bd2d62` 初始切片 | [#144](https://github.com/2667598938/yanshi/pull/144) |
| 4C-ID-001 身份替代候选 | `99766bb7ece0d89c785ee925b0bb822c4ac7fdb8` | [#145](https://github.com/2667598938/yanshi/pull/145) · [原 #32 交接](https://github.com/2667598938/yanshi/pull/32#issuecomment-7487855053) |
| 4C-GOV-001 交付矩阵 | `5d91ac2a84c423c8641f69bbdb069c11ca45f665` | [#146](https://github.com/2667598938/yanshi/pull/146) |
| 4C-COLLAB-AI-009 解散房间 | `c0812b176335ad1abaa647ce66295310c780d90e` | [#147](https://github.com/2667598938/yanshi/pull/147) |

## 运行证据

- 身份后端使用 Python 3.12.14、Docker 29.9.2、无网络 PostgreSQL 17.12。运行 `python rebuild/r1-01a/tools/migrate.py up`、`python -m pytest --tb=line -q rebuild/r1-01a/tests`、迁移 `down` 及再次 `up`，全部退出 0。73 项通过、0 失败、0 跳过，1 条依赖弃用警告。迁移应用、回滚和重新应用均提交事务。命令实录 SHA-256 `f8c3cb75e80607f6318d2d61fd7aaa67ce6d69aa159031f5ece6cb233f208bd2`。GitHub 同一候选身份专项及常规 CI 成功。回读的 [CI ZIP](https://github.com/2667598938/yanshi/actions/runs/47859056394/artifacts/16075929435) SHA-256 `b39e4fe31f271e02ff7bfa5d2a9ec435c20980deaf202e12621783e16e6c336b`，脱敏 XML SHA-256 `91e0fffb5e3f6d5d90198f2af67157f6824553366dca89d65e183d9f287c44c9`，73 通过、0 失败、0 跳过。[常规 CI](https://github.com/2667598938/yanshi/actions/runs/47859056321)
- 身份前端执行 `npm test --prefix web -- --run src/api/identity.test.js src/api/identity-legal-pagination.test.js src/api/identity-storage-lifecycle.test.js`。8 通过、0 失败、0 跳过，退出 0。原始输出 SHA-256 `cc776c476dd13e2ee52b56d328fe628f4c4dc6686feb4e6d323484fe81cdc2b5`。
- 身份浏览器用 Chromium 156.0.8078.79、隔离 PostgreSQL 和环回 TLS。运行 `python -m pytest -q --tb=line rebuild/r1-01a/tests/browser_session_check.py -k 'not a5_entry_proxy'`。22 通过、0 失败、0 跳过，2 项代理另跑，退出 0。原始输出 SHA-256 `1580cf688f47a761d22be365c5f89c2a261ab21b61446eda63afa9b1e8e270f9`。
- 代理复验运行同一浏览器文件的 `-k a5_entry_proxy`，`YANSHI_A5_PROXY_PREVIEW=1`，使用独立解释器运行合成旧栈。Nginx 镜像为 `nginx@sha256:30f1c0d78e0ad60901648be663a710bdadf19e4c10ac6782c235200619158284`。两项实际通过、0 失败、0 跳过，22 项已在直接浏览器集合运行，退出 0。原始输出 SHA-256 `4ac17e79ade55740011f98241d0e3b49ab3fa60e94582b0620e92c04ebdb5a92`。前序一次镜像源 503、两次临时脚本格式错误均发生在执行用例前；本次已补齐该用例范围。
- 房间测试使用 Node v24.22.3、npm 11.19.1。基线带新增回归执行 `npm test --prefix web -- --run tests/room-lifecycle.test.js`，退出 1，取消确认后重复队列和离页提交两项失败；修复后同一命令 6 通过，最终整个前端 `npm test --prefix web` 694 通过、1 跳过、0 失败，退出 0。该证据覆盖房间操作界面，SOC11-T44 的其他业务条件继续按原合同验收。
- 矩阵重新核对 154 产品决策、12 工程方向、555 F5 行及其中 114 个不变量，另关联 48 身份和 64 AI 专项。原 `python docs/specification-baseline/validation/verify_f5.py` 退出 0。此处为规格和追踪结构验证。

本目录文件摘要见 [SHA256SUMS](SHA256SUMS.txt)。以上是本执行者验证和 CI 制品回读，新增候选需独立审查。身份正式入口、真实外部渠道、生产旧数据及发布准备沿原门禁继续。Cloud 未观察到其他本地写入者；其他会话状态仍未核实。

公开生产检查 `/`、`/health`、`/health/ready` 均 HTTP 200。镜像发布工作流构建成功，部署作业跳过，生产实际 SHA 与 digest 尚无主机证据。[镜像运行](https://github.com/2667598938/yanshi/actions/runs/47843033172)
