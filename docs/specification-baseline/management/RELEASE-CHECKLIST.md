# 研时上线清单与发布记录

**初始结论为暂缓。** 每次发布复制一份到受控工单。由执行人逐项填写时间（带时区）、结果和脱敏证据链接，复核人签名后勾选。缺证、失败、跳过或版本变化时停止相应阶段。生产操作、DNS 切换和密钥变更分别核对授权范围。此表本身不授权操作。

| 发布记录 | 待填 |
| --- | --- |
| 目标、域名、变更窗口、授权单 | ____ |
| 执行人、独审人、回滚人、告警接收人 | ____ |
| main 完整 SHA、CI / 专项 / 镜像运行链接 | ____ |
| API 与 Web 两个完整镜像引用（各自含 `@sha256:`） | ____ |
| 上版 SHA、两个旧摘要、数据库迁移版本、可回退范围 | ____ |
| 备份编号、SHA-256、异地副本版本、恢复报告 | ____ |
| 容许数据损失时间 RPO、恢复时限 RTO、服务目标和观察期 | ____ |
| 结论、时间、遗留风险与责任人、复核记录 | 暂缓，待填 |

## 1. 锁定目标和版本

| 核对项 | [阿里云 ECS](../../../deploy/aliyun/README.md) · 当前目标 | [Azure VM](../../../deploy/azure/README.md) · 备选 |
| --- | --- | --- |
| 发布入口 | 人工确认后传 40 位 SHA 和两个完整镜像引用，ACR 或 GHCR | 脚本接收 SHA 和两个裸 digest，固定 GHCR。另有 OIDC 自动部署入口，无阿里云确认变量保护 |
| 访问与存储 | 同源 HTTPS，宿主 Nginx → 回环 18080，SQLite 单 worker，默认本地附件 | 同一代理与存储拓扑，预检固定 `https://duzhi.xin`。两个环境不能共用发布记录或数据卷 |
| 更新前检查 | 有 `release.env` 时拒绝缺库，已有文件停写后备份并验证恢复。人工排除空库、错库、仅余上版记录和配置漂移 | [#367](https://github.com/2667598938/yanshi/issues/367) 另查两代记录、路径、结构、迁移版本、配置漂移与恢复回执 |
| 运行时检查 | 脚本核验镜像与站点版本、登录及支付策略 | 脚本探测 ready，需另验两端 SHA 和公开策略 |
| 备份时钟 | 主机本地 03:15，随机延迟最多 10 分钟 | UTC 03:15，同样有随机延迟 |

- [ ] 逐项填写实际主机、域名、证书、代理、启动器、卷、数据库位置及附件后端与目标的差异。只记录脱敏标识。若为 [systemd](../../../server/deploy/部署步骤.md)，代理直达回环 8000，不能并发启动两个写入方。[12 月 8 日观察](../evidence/20261208-production-check/README.md)当时 API 版本路径返回 404，Web 版本路径返回 HTML。当前生产版本、主机和 DNS 未据此认定。
- [ ] 按[合并检查](MERGE-GATES.md)核对 PR 的 head、base、九项正式检查、独审和实际规则。合入后另查 main 同一 SHA 的 CI、迁移和 R1。核清 [#343](https://github.com/2667598938/yanshi/issues/343) 与[发布阻断](../spec/192-f5-release-gates-and-review.md)，未解决的安全、资金或数据完整性风险不得放行。
- [ ] [#462](https://github.com/2667598938/yanshi/pull/462) 的业务依赖全部合入后，在同步候选按 CI 锁定环境构建 Web，运行 `python tools/check_candidate_browsers.py`。核对 SQLite 9 项和 PostgreSQL 分页 2 项 JUnit 均无缺项、跳过、错误与失败。按 [#462 候选](https://github.com/2667598938/yanshi/commit/68de669216286db306e8cde5d5a40345fddbccd8) 逐项比对用例名，SFU 关闭态必须分别包含 390 和 1366 像素，重复同一宽度不能抵数。保留原全量回归。草稿模式的 `Not integrated` 不计通过。
- [ ] 无 Azure 晋级授权时合并标题含 `[images only]`，按[实际工作流](../../../.github/workflows/release-azure.yml)核实 images 成功、deploy 跳过。GHCR 取运行摘要，手工 ACR 取同 SHA 的构建和推送记录。逐一核实 API 与 Web 摘要和内嵌版本，禁止用移动标签。main 变化后重新选版。

## 2. 停写前准备与恢复演练

- [ ] 确认旧版本与两份镜像可取回，保留对应配置和迁移版本的受控引用。核实可用空间能同时容纳数据库、附件、压缩包、解压副本和旧恢复点。先在隔离环境演练下方两条回滚路径，记录实测 RPO / RTO。
- [ ] 按[备份和隔离恢复步骤](../../../deploy/aliyun/README.md#备份和隔离恢复验收)验证备份。使用匹配的摘要镜像、无网络、只读挂载和全新目标目录。核对 `verified=true`、`restored=true`、SQLite 完整性、外键、业务行数与附件哈希。抽查错题原图、订单凭证、工单和房主审计。迁移按适用的 B11 要求留两次演练记录。
- [ ] 把已验证包加密复制到异地独立存储。另存七牛对象版本，分开托管恢复所需密钥。记录时间、版本号和保留期限。从异地取回并解密后核对原包 SHA-256，重复隔离恢复和对象抽查。本地定时器只保留最近 14 个正式包，不能证明异地可恢复。
- [ ] 有授权后进入维护窗口，冻结配置和写入，核实实际库及卷来源。已有库在迁移前保留最终一致性快照并验证恢复，记录最后写入时间和备份摘要。需先完成异地复制或人工复核时，在运行一体化发布脚本前完成这些步骤。脚本在备份成功后会继续迁移。只有确认首次空卷才能初始化。缺库、校验失败或仅有 `.zip.unverified` 时停止。

## 3. 发布与分阶段验收

### 3.1 获取部署授权后执行

- [ ] 仅按获批目标的手册执行。记录 `YANSHI_DEPLOY_OK <完整 SHA>`、运行容器摘要、当前与上一版记录。失败时先确认是否已停服、迁移或切换容器，禁止盲目重试。

### 3.2 只读核验

- [ ] 核对 Nginx 配置、80 到 HTTPS 跳转、证书链和有效期、续期任务、HSTS、Secure Cookie、静态资源缓存及内网端口隔离。以下 Bash 检查只读公开端点。先设置获准的 HTTPS 源站 `ORIGIN`（不带尾斜杠）与 `RELEASE_SHA`。切流前可另设 `RESOLVE` 为同一域名的 `域名:443:候选IP`，无需改 DNS。切流后去掉覆盖值复验。

```bash
set -euo pipefail
: "${ORIGIN:?}" "${RELEASE_SHA:?}"
[[ "$ORIGIN" =~ ^https://[A-Za-z0-9.-]+$ && "$RELEASE_SHA" =~ ^[0-9a-f]{40}$ ]] || exit 2
opts=()
if [[ -n ${RESOLVE:-} ]]; then
  [[ "$RESOLVE" == "${ORIGIN#https://}:443:"* ]] || exit 2
  opts=(--resolve "$RESOLVE")
fi
for path in /health/ready /health/version /version.json /api/v1/config/public /api/v1/commerce/products; do
  curl -q --noproxy '*' --proto '=https' -fsS --max-time 15 "${opts[@]}" \
    -w '\n%{http_code} %{content_type}' "$ORIGIN$path" |
  python3 -c '
import json, sys
path, sha = sys.argv[1:]
body, meta = sys.stdin.read().rsplit("\n", 1)
if meta.split(";")[0].strip().lower() != "200 application/json":
    sys.exit(path + " HTTP or MIME mismatch")
d = json.loads(body)
if path.startswith("/api/") and (type(d.get("code")) is not int or d["code"] != 0):
    sys.exit(path + " business error")
if path == "/health/ready":
    ok = d["status"] == "ready"
elif path in ("/health/version", "/version.json"):
    ok = d["source_sha"] == sha
elif path == "/api/v1/config/public":
    a = d["data"]
    ok = (a["auth_password_only"] is False and a["registration_open"] is True
          and a["email_code_available"] is True and a["enabled_auth_channels"] == ["email"])
else:
    p = d["data"]
    ok = p["payment_mode"] == "manual" and p["purchasable"] is False
if not ok:
    sys.exit(path + " rejected")
print(path, "OK")
' "$path" "$RELEASE_SHA"
done
```

### 3.3 另获写入、外发及设备测试授权后执行

先确认测试环境、测试账号、收件人、可写范围、运行时间和清理责任人。停写期间不得执行。未授权或尚未恢复写入时保留待验，禁止用真实用户数据代测。结束后核对发信、邀请、上传及同步记录，按获批范围清理并复核。

- [ ] 使用获准的 QQ 测试邮箱实收验证码，记录耗时、垃圾箱和限流结果。核验注册、登录、过期及重复验证码拒绝、非 QQ 邮箱拒绝、刷新和退出。保持 `MAIL_CONSOLE=false`，不记录地址、验证码、Cookie、凭据或原始响应。在线支付和第三方渠道保持关闭。
- [ ] 在 iOS Safari、Android Chrome 真机记录系统和浏览器版本。通过 HTTPS 等待 `/sw.js` 接管，关页断网重开，核对离线应用壳、联网补同步、切号隔离、版本更新和通知允许与拒绝。检查 API 和私图未入公共缓存。单列主屏幕启动及通知实际到达结果，参见 [T65](../../acceptance-checklist.md)。桌面模拟不能替代真机。
- [ ] 双端走查计时互斥、房间邀请、附件上传与跨设备读取。核实最终生效的 `ROOM_SFU_ENABLED=false`、历史房间入口禁用、令牌拒绝和普通房间可用。按 [#426 与 #431](SFU-ACCEPTANCE.md) 独立验收 25 人全互订 1,200 路首帧，未通过前禁止开启。

## 4. 观察、停止与回滚

- [ ] 切流前确定阈值、持续时间、告警接收人和升级路径。观察外部 HTTPS、ready、双端版本、5xx 比例、P95 延迟、容器重启、内存、磁盘、证书余期、SMTP 失败、最近成功备份与异地副本年龄。核对 `systemctl list-timers yanshi-backup.timer` 和服务退出状态。在隔离环境模拟探针失败和备份过期，记录告警送达、确认、恢复通知与用时。
- [ ] 版本错配、不可就绪、鉴权或支付越界、数据不一致或超过约定阈值时停止切流，隔离写入，通知回滚人。保留故障版本、迁移状态和增量写入证据，核对当前实际运行版本。脚本失败时 `previous-release.env` 可能指向更早版本。
- [ ] **旧版兼容当前库**时，先在恢复副本验证旧代码及迁移入口可用，再按授权手册使用已记录的旧 SHA 和两个旧摘要恢复。若旧版不能识别当前迁移版本，停止这条路径。
- [ ] **迁移不兼容或数据受损**时，在新卷恢复已验证的迁移前快照与对应对象，核对回滚点后新增写入的补偿方案及获准损失范围。隔离验证旧版后才切换单一写入方。保留原卷，禁止覆盖运行库或自动降级迁移。
- [ ] 回滚后仅用旧 SHA 执行第 3.2 节的只读核验。不得重复部署。确认恢复写入且第 3.3 节的授权仍有效后，按需复测获批业务。复核业务对账、告警恢复和备份计划。观察期结束后记录继续运行或回滚的结论、时间和复核人。只归档脱敏证据。
