# 4C-LEARN-014 合成错题历史影子迁移与对账

实现与自测由 Codex 3 完成，独立审查交 Codex 1。固定代码和规范基线为 [`814b8fe2f998f7fde333b41f7e6a77f1005bd11c`](https://github.com/2667598938/yanshi/tree/814b8fe2f998f7fde333b41f7e6a77f1005bd11c)。本卡复验 F2 稳定映射、墓碑与隔离演练，以及 F5 同输入复现和增量故障恢复。[派工](https://github.com/2667598938/yanshi/pull/61#issuecomment-7458582319) · [F2 迁移设计 §映射与质量](../../specification-baseline/spec/77-f2-migration-design.md#L28) · [F5 迁移与回滚](../../specification-baseline/spec/190-f5-implementation-and-migration-plan.md#L16)

## 夹具和验收

`learn014_probe` 只包含合成数据。水位 10 有两条可读记录、一条仅有墓碑的记录，以及两条异常。两个账号共享源记录 ID `same-id`。水位 11 加入一条内容修订、一条有效新记录和一条异常。影子 ID 是来源系统、合成账号、源记录和固定子键 `mistake` 的 JSON 数组经 UTF-8 SHA-256 得到的 64 个十六进制字符。源哈希单独记录原始正文与删除标志。两种摘要的编码只用于固定夹具。

| 验收 | 探针约束 |
| --- | --- |
| 同水位重跑与独立重建 | 数据库一导入水位 10，复跑一次。空数据库二重新建立相同来源并导入水位 10。比较排序后的影子行、源 revision、ID、来源哈希、异常和水位报告。 |
| 同 ID 不串账号 | `acct-a/same-id` 和 `acct-b/same-id` 得到不同 ID，正文和来源独立。对账要求两账号均有该记录。 |
| 保留墓碑、历史和异常 | 墓碑只有删除标志和来源标识，正文保持空。旧历史保存在影子正文。错误 JSON 和未知历史结构分别写入异常表。正式轮次与结算哨兵表计数始终为零。 |
| 故障后重跑 | 水位 11 在写完影子行、异常与完成水位后触发异常，psql 断开时回滚。核对水位 10 报告完全一致。再次导入水位 11，应只新增预期记录，修订保留原 ID，异常及完成水位各留一条新记录。 |

## 复验

需要 Bash、Docker 和下列固定镜像。运行在无网络、未发布端口、无宿主目录挂载的一次性容器，退出时删除容器和匿名卷。把第二个代码块保存为临时 `run-shadow.sh`，在仓库根目录执行以下命令。

```bash
probe=docs/four-codex/codex-3/4C-LEARN-014-review-legacy-shadow.sql
logs="$(mktemp -d)"
bash -n run-shadow.sh
bash run-shadow.sh "$probe" "$logs"
cat "$logs"/{exits,verify-first,import-injected,verify-retry}.log
sha256sum "$probe" "$logs"/verify-*.log "$logs"/import-injected.log
```

```bash
#!/usr/bin/env bash
set -euo pipefail
probe="${1:?pass the SQL fixture path}"
logs="${2:?pass an empty log directory}"
mkdir -p "$logs"
image='postgres@sha256:cd0e9518bda5f2ea667ff84d22795d089720c883f288e215d97ce57437e8ef37'
box="learn014-shadow-$$"
trap 'docker rm -fv "$box" >/dev/null 2>&1 || true' EXIT
docker run -d --network none --name "$box" -e POSTGRES_HOST_AUTH_METHOD=trust "$image" >"$logs/container.log"
docker cp "$probe" "$box:/tmp/probe.sql"
for ((i=0; i<100; i++)); do
  if docker exec "$box" grep -q '^1$' /var/lib/postgresql/data/postmaster.pid 2>/dev/null &&
     docker exec "$box" pg_isready -q -U postgres; then break; fi
  sleep 0.2
done
run() {
  local name="$1" phase="$2" watermark="$3" inject="$4" db="${5:-postgres}" code=0
  docker exec "$box" psql -X -U postgres -d "$db" -v "phase=$phase" \
    -v "watermark=$watermark" -v "inject_failure=$inject" -f /tmp/probe.sql \
    >"$logs/$name.log" 2>&1 || code=$?
  printf '%s=%s\n' "$name" "$code" >>"$logs/exits.log"
  if [[ "$inject" == true ]]; then
    test "$code" -eq 3
    grep -q 'ERROR: *LEARN014_INJECTED' "$logs/$name.log"
  else
    test "$code" -eq 0
  fi
}
run setup setup 10 false
run import-first import 10 false
run verify-first verify 10 false
run import-repeat import 10 false
run verify-repeat verify 10 false
cmp "$logs/verify-first.log" "$logs/verify-repeat.log"

docker exec "$box" createdb -U postgres rebuild
run setup-rebuild setup 10 false rebuild
run import-rebuild import 10 false rebuild
run verify-rebuild verify 10 false rebuild
cmp "$logs/verify-first.log" "$logs/verify-rebuild.log"

run import-injected import 11 true
run verify-rolled-back verify 10 false
cmp "$logs/verify-first.log" "$logs/verify-rolled-back.log"
run import-retry import 11 false
run verify-retry verify 11 false
first_id=$(awk '$1 == "acct-a" && $3 == "same-id" { print $9 }' "$logs/verify-first.log")
retry_id=$(awk '$1 == "acct-a" && $3 == "same-id" { print $9 }' "$logs/verify-retry.log")
test "${#first_id}" -eq 64
test "$first_id" = "$retry_id"
printf 'replay=rebuild=rollback_state; updated_shadow_id=%s\n' "$retry_id"
```

## 实际结果

Linux amd64、Docker 29.9.2、PostgreSQL 16.16（Debian `16.16-1.pgdg12+1`）。初次试跑发现验证阶段的 PL/pgSQL `CASE` 表达式需加括号，修正后完整复验退出 0。脚本检查了故障注入日志和预期退出码。

| 检查点 | 可读影子 | 墓碑 | 异常 | 已完成水位 | 正式轮次 | 正式结算 |
| --- | ---: | ---: | ---: | --- | ---: | ---: |
| 首次导入，原库重跑，独立重建，故障后 | 2 | 1 | 2 | 10 | 0 | 0 |
| 故障后重跑水位 11 | 3 | 1 | 3 | 10、11 | 0 | 0 |

阶段实际退出码如下。

```text
setup=0
import-first=0
verify-first=0
import-repeat=0
verify-repeat=0
setup-rebuild=0
import-rebuild=0
verify-rebuild=0
import-injected=3
verify-rolled-back=0
import-retry=0
verify-retry=0
```

水位 11 故障阶段打印 `SELECT 7`、`INSERT 0 2`、`INSERT 0 1`、`INSERT 0 1`，随后报 `LEARN014_INJECTED after shadow, exception and watermark writes`。故障后的报告与首次报告逐字节相同。水位 11 重跑后，`acct-a/same-id` 的 revision 从 1 变为 2，ID 仍为 `9bd215b65dbf0a785877b558293cb8be5769612394d4bea05783f008d0442bd7`。`acct-b/same-id` 的 ID 为 `938aa71c61706b6a19d6edca8085c40f8d923010b8b11016f17230de60d13fe4`。

| 材料 | SHA-256 |
| --- | --- |
| 合成 SQL | `04949ea799d34b70353824f64a6f08bdeb6822b395bf3e1ef93f25285a5be683` |
| 首次、同库重跑、独立重建及故障回滚的对账日志 | `0c6ce58f6315b988ee0af9a68ebcc965c5635ddb6f6aa915590b9cb296840cb1` |
| 故障注入日志 | `5217a06bcd5918b7d57db6f53228d490f474cab4a92b2d74646725f85625e0f2` |
| 水位 11 重跑对账日志 | `4e0e20fd9ed4dbb525cd24459092bc726eebb322b0e93822d422b4f12350e409` |

请 Codex 1 独立复验上述四份一致报告、故障退出码、重跑后的稳定 ID 和零正式事实，并记录候选完整 `reviewed_sha`。实际旧数据映射、正式迁移、灰度兼容策略和生产演练由后续授权卡负责；旧端升级、混合写入与删除行为仍按 #61 跟踪。[兼容预检](https://github.com/2667598938/yanshi/pull/61)
