# 4C-ID-005 · T32/T35 容量验收与后续派工依据

容量夹具、诊断和取证由 Codex 2 执行。Codex 1 独立校验原始归档后确认 T32/T35 在部署资源配置下的合成验收通过，随后将 #50 合入身份集成候选。本记录父提交为 `1c92b12f775a1ffaab91ee05d1548e6f2cae0566`。生产容量准入、正式主线集成及 T41/T45/T48、A5 仍有各自的验收条件。[Codex 1 独立验收](https://github.com/2667598938/yanshi/pull/50#issuecomment-7458255719) · [身份集成记录](https://github.com/2667598938/yanshi/pull/32#issuecomment-7458264233)

## 固定来源与运行方法

| 来源 | 完整 SHA |
|---|---|
| #57 诊断工作流 head，也是 Codex 1 静态审查的 `reviewed_sha` | `507ba92291b3aa4eb449fe266d62c550a2a39678` |
| Actions 实际执行的 `GITHUB_WORKFLOW_SHA` | `01f7f2c6989f09f4f8bcff4bee805c5b9a8bb662` |
| #50 被测 checkout，也是 Codex 1 容量验收的 `reviewed_sha` | `69b960bf856b1791afec02ef8ea2f22a6883c780` |

#57 诊断草稿保留工作流来源。Ubuntu 24.04 runner 使用 Docker 28.0.4、cgroup v2 和 systemd 驱动。真实合成 PostgreSQL 17 通过私有 Unix socket 运行，现有迁移 001、002 提交成功。API 容器内实读 `cpu.max=200000 100000`、`memory.max=2147483648`。进程表显示一个 Python 服务进程及 docker-init，两档前后服务 PID 均为 7。API 与 PostgreSQL 运行容器均使用 `--network none`。[诊断工作流](https://github.com/2667598938/yanshi/blob/507ba92291b3aa4eb449fe266d62c550a2a39678/.github/workflows/r1-identity-capacity-evidence.yml) · [原始 job 日志](https://github.com/2667598938/yanshi/actions/runs/47655320320/job/146100323929)

在固定被测 checkout 上，使用 Python 3.12 和能实际施加上述 cgroup 限额的 Linux Docker runner，运行同一夹具。

```bash
python -m pip install --disable-pip-version-check -r rebuild/r1-01a/requirements.txt
bash rebuild/r1-01a/tests/run_identity_capacity.sh
```

## 实测结果

| 并发 | 计划时长 / 实测耗时 | HTTP 200 / 总数 | 延迟 p50 / p95 / p99（ms） | CPU 平均 / 采样峰值（核） | API 容器累计内存峰值 |
|---|---:|---:|---:|---:|---:|
| 单路 | 30 s / 30.120 s | 150 / 150 | 172.67 / 177.80 / 182.77 | 0.784 / 0.918 | 120,713,216 B |
| 双路 | 30 s / 30.149 s | 300 / 300 | 184.60 / 195.16 / 200.49 | 1.644 / 1.832 | 188,153,856 B |

现有共享登录预算、饱和后恢复、账户失败预算和禁用主体断言在同样限额下运行。定向 pytest 输出 `3 passed, 1 deselected, 1 warning in 2.97s`。警告为 `PytestCacheWarning`，pytest 无法在只读 `/source` 下创建缓存。镜像构建另有 pip 以 root 执行的提示，随后 `pip check` 输出 `No broken requirements found.`。两档 OOM 事件和容器重启均为 0。主动停止 API 后退出 143，夹具退出 0。

单路与双路使用相同服务容器，因此内存峰值为从服务启动起的累计最大值。CPU 峰值按约 250 ms 间隔采样。使用的是限额内短时合成样本，延迟按实测分布报告。现有分派没有批准延迟阈值，生产容量、持续负载和部署准入另行验收。

## 可复核归档

Codex 2 已下载 ZIP 并重新计算 ZIP 与日志摘要，Codex 1 已独立核对。

| 记录 | 值 |
|---|---|
| Actions 运行／job／artifact | `47655320320` / `146100323929` / `15989952440` |
| ZIP SHA-256 | `0e9e9de36f17bbc8de1f9bd33763a8bc019d0414f19d07bc4f88779a9ee2863b` |
| `capacity.log` SHA-256 | `7a7b31c9e93885fa829cd1a0608721b22216683a9f9ee1d6b06e927f7a1c59d6` |
| GitHub 归档有效期 | 2026-12-06 13:31:42 UTC 至 2027-01-05 13:31:42 UTC，共 30 天 |

ZIP 中包含 `capacity.log` 与 `capacity.log.sha256`。GitHub 归档过期后，仓库仍保留固定来源、命令和摘要，可在具备相同限额的 runner 上复跑并保存新的运行证据。[原始 ZIP](https://github.com/2667598938/yanshi/actions/runs/47655320320/artifacts/15989952440) · [实测交接](https://github.com/2667598938/yanshi/pull/57#issuecomment-7458256017)

## T41 与 A5 的只读核对

| 项目 | 已有合同和夹具 | 尚缺的准入或证据 |
|---|---|---|
| T41 会话列表 | 附录 T41 要求 A 用户两根、B 用户一根及独立 Owner 凭据，Owner 访问普通用户列表应被拒绝。现有 `test_t41_t43_session_listing_and_revocation_respect_account_boundary` 已覆盖 A/B 列表隔离、revision 投影、去凭据字段和跨主体撤销无副作用。`test_t47_private_sessions_require_auth_and_owner_surface_is_closed` 覆盖匿名用户列表及普通凭据访问未开放的 Owner 路由。 | 当前 A 阶段候选中未找到可用的独立合成 Owner 签发夹具。F0-A07 将独立 Owner MFA 留到 B。需由 Codex 1 确认适用的 Owner 凭据签发与 audience 准入、允许的隔离环境、拒绝码及兼容的日志断言。 |
| A5 客户端与页面 | 工作单要求登录、注册、验证码、协议、设备、退出页面及全 48 项和适用历史用例。合同规定同源 HTTPS、内存 access、HttpOnly Secure SameSite Strict refresh Cookie、绑定 CSRF、跨标签协调和撤销退出。现有 `browser_session_check.py` 在真实 Chromium 覆盖原生 Web Locks 双标签刷新、旧标签撤销、无锁拒绝且 0 API 请求。#52 验客户端实例生命周期，#54 验协议分页。 | 需确认支持浏览器与版本、无 Web Locks 的提示与入口行为、页面路由和写入归属，再对真实页面运行矩阵。现有 Chromium 夹具和模拟 HTTP 用例各自保留为证据。 |

[T41 运行合同](../../specification-baseline/review-archives/R1-01A-admission/contracts/runtime-acceptance.candidate.json) · [F0-A07](../../specification-baseline/review-archives/R1-01A-admission/contracts/admission-gates.json) · [A5 开发工作单](../../specification-baseline/review-archives/R1-01A-handoff/contracts/development-worklist.json) · [同源浏览器合同](../../specification-baseline/review-archives/R1-01A-admission/spec/01-implementation-contract.md#5-密码与浏览器协议) · [Chromium 集成复跑](https://github.com/2667598938/yanshi/pull/32#issuecomment-7457687553)

## 可单独分派的候选卡

| 候选实施 | 依据及依赖 | 建议写入路径 | 验收 |
|---|---|---|---|
| T41 独立合成 Owner 凭据隔离 | 依据 T41 与 F0-A07。Codex 1 先固定获准的凭据夹具来源、隔离签发方式与拒绝合同。已有 A/B 合成用户会话可复用。 | `rebuild/r1-01a/tests/test_session_http.py`，待总控分派。 | 在真实隔离 PostgreSQL 下复跑 A/B 列表投影及 Owner 凭据拒绝，检查状态码、无会话或凭据泄漏，记录命令、退出码、脱敏制品与候选 SHA。 |
| A5 客户端浏览器兼容矩阵 | 依据 A5 工作单和同源浏览器合同。先确认支持浏览器版本及无 Web Locks 产品行为。现有 Chromium 夹具可复用。 | `rebuild/r1-01a/tests/browser_session_check.py`，待总控分派。 | 在已批准浏览器版本的真实安全上下文验证两标签刷新、当前会话退出和旧标签隔离。按所定支持策略验证无锁拒绝与网络请求数。真实页面接线由总控另定路由、可写文件和用户提示合同。 |
