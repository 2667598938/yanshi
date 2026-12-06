# 4C-LEARN-012 PostgreSQL 并发与回滚证据

实现和自测为 Codex 3，独立审查交 Codex 1。固定代码与规范基线为 `be7268152f21d4006df285badc85cd16bf5d59f5`，派工来自 Codex 1 对候选合同的审查记录。[派工与路径](https://github.com/2667598938/yanshi/pull/59#issuecomment-7458351138)

| 已批准条款 | 夹具验证 |
| --- | --- |
| DB-C09 | 两个独立写连接竞争同一正式轮次。已提交的轮次只保留一条结算和一条下一轮。分别触发 `occurrence_id` 唯一约束和 `(cycle_id, ordinal)` 唯一约束，核对数据库返回的约束名。 |
| TX05 | 两个写连接按 target → cycle → occurrence 加锁。另一个种子周期写入尝试、结算、状态、下一轮和 outbox 后故障退出，复查原轮次仍未结算，其他写入全部回滚。独立练习尝试没有推进任何正式周期。 |

[DB-C09](https://github.com/2667598938/yanshi/blob/be7268152f21d4006df285badc85cd16bf5d59f5/docs/specification-baseline/spec/76-f2-transactions-constraints.md#L15) · [TX05](https://github.com/2667598938/yanshi/blob/be7268152f21d4006df285badc85cd16bf5d59f5/docs/specification-baseline/spec/76-f2-transactions-constraints.md#L43) · [复习表定义](https://github.com/2667598938/yanshi/blob/be7268152f21d4006df285badc85cd16bf5d59f5/docs/specification-baseline/spec/71-f2-learning-exam-material.md#L595) · [正式复习工程验收](https://github.com/2667598938/yanshi/blob/be7268152f21d4006df285badc85cd16bf5d59f5/docs/specification-baseline/spec/188-f5-engineering-invariant-specs.md#L15)

固定 schema 为 `learn012_probe`。整数主键与布尔状态只用于合成夹具。周期 1 的原轮次为 11，用于并发；周期 2 的原轮次为 21，用于注入故障。并发连接分别写入或尝试写入同一轮次，观察连接用 `pg_blocking_pids` 核对确由第一个写连接阻塞，随后才释放首个事务。先取得锁的事务提交仅用于制造可复验的 SQL 时序。

## 复验命令

在仓库根目录运行。需要 Bash、可用的 Docker 服务以及下列固定镜像。容器不发布端口，使用 `--network none`，不挂载宿主目录，退出时删除容器及其匿名卷。保存下面的代码块到临时 `run-probe.sh` 后执行以下命令。

```bash
probe=docs/four-codex/codex-3/4C-LEARN-012-postgres-invariant-probe.sql
logs="$(mktemp -d)"
bash -n run-probe.sh
bash run-probe.sh "$probe" "$logs"
cat "$logs"/{exits,latch,contender,rollback,verify}.log
sha256sum "$probe" "$logs"/{setup,writer,contender,latch,rollback,verify,exits}.log
```

```bash
#!/usr/bin/env bash
set -euo pipefail
probe="${1:?pass the SQL fixture path}"
logs="${2:?pass an empty log directory}"
mkdir -p "$logs"
image='postgres@sha256:cd0e9518bda5f2ea667ff84d22795d089720c883f288e215d97ce57437e8ef37'
box="learn012-probe-$$"
release="$logs/release.fifo"
trap 'docker rm -fv "$box" >/dev/null 2>&1 || true; rm -f "$release"' EXIT
docker run -d --network none --name "$box" -e POSTGRES_HOST_AUTH_METHOD=trust "$image" >"$logs/container.log"
docker cp "$probe" "$box:/tmp/probe.sql"
for ((i=0; i<100; i++)); do
  if docker exec "$box" grep -q '^1$' /var/lib/postgresql/data/postmaster.pid 2>/dev/null &&
     docker exec "$box" pg_isready -q -U postgres; then break; fi
  sleep 0.2
done
session() {
  local phase="$1"
  docker exec -i -e "PGAPPNAME=learn012_$phase" "$box" \
    psql -X -U postgres -d postgres -v "phase=$phase" -f /tmp/probe.sql
}
observe() {
  docker exec "$box" psql -X -U postgres -d postgres -Atc "$1"
}
session setup >"$logs/setup.log" 2>&1
printf 'setup=%s\n' "$?" >"$logs/exits.log"
mkfifo "$release"
exec 3<>"$release"
session writer <"$release" >"$logs/writer.log" 2>&1 &
writer_pid=$!
for ((i=0; i<100; i++)); do
  observe "SELECT pid FROM pg_stat_activity WHERE application_name = 'learn012_writer'
    AND state = 'idle in transaction' AND query LIKE 'INSERT INTO outbox_events%';" >"$logs/staged.log"
  if [[ -s "$logs/staged.log" ]]; then break; fi
  sleep 0.2
done
test -s "$logs/staged.log"
session contender </dev/null >"$logs/contender.log" 2>&1 &
contender_pid=$!
for ((i=0; i<100; i++)); do
  observe "SELECT w.pid, c.pid, c.wait_event_type FROM pg_stat_activity w,
    pg_stat_activity c WHERE w.application_name = 'learn012_writer'
    AND c.application_name = 'learn012_contender'
    AND w.pid = ANY(pg_blocking_pids(c.pid));" >"$logs/latch.log"
  if [[ -s "$logs/latch.log" ]]; then break; fi
  sleep 0.2
done
test -s "$logs/latch.log"
printf 'commit\n' >&3
wait "$writer_pid"
printf 'writer=%s\n' "$?" >>"$logs/exits.log"
wait "$contender_pid"
printf 'contender=%s\n' "$?" >>"$logs/exits.log"
exec 3>&-
rollback_exit=0
session rollback </dev/null >"$logs/rollback.log" 2>&1 || rollback_exit=$?
printf 'rollback=%s\n' "$rollback_exit" >>"$logs/exits.log"
test "$rollback_exit" -eq 3
grep -q 'ERROR: *LEARN012_TX05_INJECTED' "$logs/rollback.log"
session verify >"$logs/verify.log" 2>&1
printf 'verify=%s\n' "$?" >>"$logs/exits.log"
```

## 实测记录

环境为 Linux amd64、Docker 29.9.2、PostgreSQL 16.16（Debian `16.16-1.pgdg12+1`）。`bash -n run-probe.sh` 和完整复验命令均退出 0。夹具分阶段退出码为 `setup=0 writer=0 contender=0 rollback=3 verify=0`。`rollback=3` 是 psql 在 `ON_ERROR_STOP` 模式遇到注入 SQL 错误后的预期结果。脚本核对退出码和注入标记后才验证持久状态。

| 周期 | 原轮次已结算 | 尝试 | 结算 | 下一轮 | outbox |
| --- | ---: | ---: | ---: | ---: | ---: |
| 1（并发） | 1 | 1 | 1 | 1 | 1 |
| 2（回滚） | 0 | 0 | 0 | 0 | 0 |

自由练习尝试数为 1，关联正式轮次为空。原始日志摘要如下。

```text
latch.log      124|145|Lock
contender.log  committed_state = t
               NOTICE: SQLSTATE 23505 from settlement_per_occurrence
               NOTICE: SQLSTATE 23505 from occurrence_cycle_ordinal
rollback.log   INSERT 0 1 / INSERT 0 1 / UPDATE 1 / INSERT 0 1 / INSERT 0 1
               ERROR: LEARN012_TX05_INJECTED after attempt, settlement, next occurrence and outbox
verify.log     cycle 1: 1|1|1|1|1
               cycle 2: 0|0|0|0|0
               practice_attempts = 1
```

本次夹具 SQL 的 SHA-256 为 `1dfc686f2c69f6e92a3e38347e9d5b8d092e9027f1faf901e888ed855c5f0b12`。日志哈希保留用于识别本次运行，重跑时 PID 会变化。

| 日志 | 本次 SHA-256 |
| --- | --- |
| setup.log | `e973c448be997b7d7bd1f532f7717d43a91e633cb9bb6807f175f00496b7d7eb` |
| writer.log | `fda889937312797297191b3c7d84d6c3a7b119eaea4eb84e2fa9783008a37e96` |
| contender.log | `6e592e44ac6bb946a1290513cfe6c15a7a730b9af0e70ad7623840cc287f34f4` |
| latch.log | `2f249d28b2d2f7da6edb3681bffdfa80dd1c79ad2bd6c14a86cf11f372c8553b` |
| rollback.log | `f5a20c19c14270dd65a362ac775ea305a5c3356e0ca6c624fe6ae6126a850856` |
| verify.log | `6bcc9076777462fc38233b54b589294b9093ddde53ad5dc67b6701548e49f15c` |
| exits.log | `99c641fda20088296e3af562001bc131bf08bc0ab59e3146e1caa49043c8a8be` |

## 后续验收

请 Codex 1 复跑固定夹具，独立核对锁等待、两次约束拒绝和故障后五列计数，再记录候选完整 `reviewed_sha`。本卡只执行 PostgreSQL 夹具和脚本校验。正式服务、正式迁移及用户结果需在后续授权卡验证。首期复习类型、同轮结果保留策略、转自由练习以及证据来源仍需批准，正式身份和迁移依赖见合同审查。[合同审查](https://github.com/2667598938/yanshi/pull/59#issuecomment-7458351138)
