# 4C-ID-001 · T32/T35 容量复验检查点

- 实现与自测由 Codex 2 执行。父提交为 `c8f61d4375ee2597575a373f3469276e499f9c00`，候选完整 SHA 见增量 PR。Codex 1 负责独立审查并登记 `reviewed_sha`。
- 目标配置为 API 2 CPU、2 GiB、一个 Uvicorn 服务进程，配合独立合成 PostgreSQL。保留候选现有 Argon2 参数和两个 KDF 槽位。API 与数据库均使用无网络容器，通过私有 Unix socket 交互。[分派与验收范围](https://github.com/2667598938/yanshi/pull/32#issuecomment-7457863212) · [部署资源配置](https://github.com/2667598938/yanshi/blob/278058a7d7a89a3600ed7d8d1240f789cae83231/deploy/azure/compose.yaml#L22-L23)

## 复验命令

在一个可施加容器级 cgroup v2 限额的 Linux Docker 环境中，从候选检出目录运行。宿主 Python 需安装仓库依赖，Docker daemon 能读取本地临时目录的 bind mounts，容器名 `yanshi-a1-pg-local` 需可用。Cloud 代理环境可由 `CODEX_PROXY_CERT` 提供构建阶段的根证书，TLS 校验保持启用。

```bash
python3 -m venv /tmp/yanshi-capacity-venv
/tmp/yanshi-capacity-venv/bin/python -m pip install -r rebuild/r1-01a/requirements.txt
PYTHON=/tmp/yanshi-capacity-venv/bin/python bash rebuild/r1-01a/tests/run_identity_capacity.sh
```

夹具建库并运行 001、002 两个现有迁移，启动一个 Uvicorn worker。请求开始前校验 API 容器内的 `cpu.max` 与 `memory.max`。每档使用一个或两个并发客户端运行固定 30 秒，单路每 0.2 秒最多发起一个合成成功登录请求，并限制请求总数。输出包括 HTTP 状态计数、成功延迟 p50/p95/p99、约每 250 ms 采样的容器 CPU 核数峰值与平均值，以及自容器启动以来的内存峰值。脚本记录容器进程表、服务 PID、OOM 事件、重启次数和退出状态，并在同一资源限制下跑三项现有并发预算与恢复回归。延迟仅报告实测分布，当前分派没有批准延迟阈值。

## Cloud 自测实录

当前 Cloud Docker Server 为 29.9.2，daemon 报告 `cgroup=2 driver=none`，并输出 `Running in rootless-mode without cgroups. Systemd is required to enable cgroups in rootless-mode.` 独立限额探针执行成功，实际读到父环境的 4 CPU 与 16 GiB。

```text
$ docker --host=unix:///var/run/docker.sock run --rm --network none --cpus 2 --memory 2g --memory-swap 2g --entrypoint sh postgres:17 -c 'cat /proc/self/cgroup /sys/fs/cgroup/cpu.max /sys/fs/cgroup/memory.max'
0::/
400000 100000
17179869184
```

首次构建因 Cloud 代理 CA 缺失在 `pip install` 处退出 1。传入构建 secret 后，依赖安装和 `pip check` 通过。真实合成 PostgreSQL 17 启动并应用迁移，输出 `CREATE SCHEMA`、`CREATE TABLE`、`DO`、`DO`、`COMMIT`。镜像摘要为 `sha256:97fb53376be3e4fb1a8a61421daa69dcc3bf2fa39bda3259f5245f9a455af1a9`。

使用上方夹具命令在 Cloud 复核，宿主 `PYTHON` 指向预装相同仓库依赖的 `/tmp/yanshi-id-venv/bin/python`。实际输出如下。容器收到清理阶段的 `docker stop` 后退出 143。

```text
API config NanoCpus=2000000000 Memory=2147483648 MemorySwap=2147483648 Network=none
RuntimeError: Expected actual cgroup limits of 2 CPU and 2 GiB, found cpu.max=400000 100000, memory.max=17179869184
API final state={"Status":"exited","Running":false,"OOMKilled":false,"ExitCode":143,...} restarts=0
capacity harness exit=1
```

限额检查发生在首次登录之前，两档样本和受限回归均未执行。

`bash -n rebuild/r1-01a/tests/run_identity_capacity.sh` 与 Python `compile()` 均退出 0。执行下列收集命令退出 0，输出 `3/4 tests collected (1 deselected) in 0.09s`。

```bash
python -m pytest --collect-only -q rebuild/r1-01a/tests/test_login_authority.py \
  -k 'shared_across_service_instances or known_and_unknown_receive_same_failure_budget or disabled_principal'
```

## 还需复验的验收项

两档登录样本、资源峰值与并发预算回归需由 Codex 1 协调可施加真实 2 CPU、2 GiB 的 Linux Docker runner，然后以候选 SHA 重跑上方命令。之前 4 CPU、16 GiB 的合成结果保留为历史基线。实际生产容量准入以及 T41/T45/T48、A5 继续按原验收条件跟踪。[历史基线](https://github.com/2667598938/yanshi/pull/32#issuecomment-7457764320)
