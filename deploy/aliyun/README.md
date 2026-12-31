# 阿里云 ECS 部署（研时 yanshi）

> **当前发布目标为阿里云 ECS。** 主机、域名、备案、证书、凭据可用性和运行版本均须按[上线清单](../../docs/specification-baseline/management/RELEASE-CHECKLIST.md)核实。本文不证明已部署或已获授权。确认部署窗口和回滚责任人后，才可按授权运行带 `YANSHI_CONFIRM_DEPLOY=YES` 的命令。DNS 变更另行确认。
>
> [Azure 备选](../azure/README.md)仍有条件部署入口，不受上述变量保护。无生产授权时合并标题须含 `[images only]`。

目标规格与示例配置如下。

- ECS 2 核 2G / Ubuntu 24.04，示例域名 `duzhi.xin`。使用前核对获批的实例与站点。
- 浏览器 HTTPS → 宿主 Nginx → `127.0.0.1:18080` → web/api 容器
- SQLite 单 worker，数据与本地 uploads 在 Docker volume `yanshi-data`

## 硬性发布门槛

1. 代码已合并到 `main`，CI 通过；部署使用 **commit + 镜像 digest**，禁止 `:main`、`:latest`。
2. 真实 SMTP 已配置，QQ 邮箱验证码可真实送达。保持 `ROOM_SFU_ENABLED=false`。
3. 生产环境保持：`AUTH_PASSWORD_ONLY=false`、`AUTH_CHANNELS=email`、`AUTH_EMAIL_DOMAINS=qq.com`、`REGISTRATION_OPEN=true`。
4. 微信/QQ/手机号/GitHub 默认不加入 `AUTH_CHANNELS`；没有凭证和真实联调不启用。
5. `COMMERCE_PAYMENT_MODE=manual`、`COMMERCE_ONLINE_ENABLED=false`；真实扣费/退款联调另行确认。
6. 你本人确认后，才执行第 6 节。

## 1. 安全组

入方向只放行：

| 端口 | 来源 | 用途 |
| --- | --- | --- |
| 22 | 你的固定 IP | SSH |
| 80 | 0.0.0.0/0 | HTTP / ACME |
| 443 | 0.0.0.0/0 | HTTPS |

`18080`/`8000` 只绑定本机，安全组不要放行。

## 2. Docker 与 swap

```bash
sudo apt update && sudo apt upgrade -y
sudo apt install -y ca-certificates curl python3
curl -fsSL https://get.docker.com | sudo sh
sudo systemctl enable --now docker
sudo docker version && sudo docker compose version   # Compose 需 2.30+
```

2G 内存建议加 2G swap：

```bash
sudo fallocate -l 2G /swapfile && sudo chmod 600 /swapfile
sudo mkswap /swapfile && sudo swapon /swapfile
echo '/swapfile none swap sw 0 0' | sudo tee -a /etc/fstab
free -h
```

## 3. 安装部署资产

```bash
set -eu
sudo install -d -m 0755 /opt/yanshi
sudo install -d -m 0700 /etc/yanshi
sudo install -d -o 10001 -g 10001 -m 0700 /var/backups/yanshi
sudo install -m 0644 deploy/aliyun/compose.yaml /opt/yanshi/compose.yaml
sudo install -m 0750 deploy/aliyun/deploy.sh /usr/local/sbin/yanshi-deploy
sudo install -m 0750 deploy/aliyun/backup.sh /usr/local/sbin/yanshi-backup
sudo install -m 0644 deploy/aliyun/yanshi-backup.service /etc/systemd/system/
sudo install -m 0644 deploy/aliyun/yanshi-backup.timer /etc/systemd/system/
sudo install -D -m 0644 deploy/aliyun/security-headers.conf /etc/nginx/snippets/yanshi-security-headers.conf
```

**仅限确认首次安装时创建配置。** 已有部署跳过下方整段，先核对并备份原配置，已有部署缺文件时停下排查。确认 `/etc/yanshi` 是受控的 root 专用目录。以下命令以 0600 的临时文件写入模板，再用同目录硬链接排他创建。目标已存在（含悬空链接）、权限不足或写入失败时停止，禁止强制覆盖或继续发布。

```bash
set -eu
sudo sh -eu -c '
  umask 077
  stage=$(mktemp /etc/yanshi/.server.env.XXXXXXXX)
  cleanup() { rm -f -- "$stage"; }
  trap cleanup EXIT
  cat > "$stage"
  test -s "$stage"
  ln -T -- "$stage" /etc/yanshi/server.env
' < deploy/aliyun/server.env.example
```

仅首次新库按下列要求配置 `/etc/yanshi/server.env`。已有库须保留原加密材料、数据库路径及附件映射，禁止套用新库密钥生成步骤。

- `JWT_SECRET`、`AI_KEY_ENC_SECRET`：各运行一次 `openssl rand -hex 48`，两个值必须不同。
- `ADMIN_EMAIL`、`ADMIN_PASSWORD`：管理员账号，密码至少 12 位。
- `SMTP_HOST`、`SMTP_PORT`、`SMTP_USER`、`SMTP_PASSWORD`、`SMTP_FROM`：现网服务器已有则在部署时迁移；更换邮箱授权码只改这组变量。
- `PUBLIC_ORIGIN`、`CORS_ORIGINS`：必须为同一个 HTTPS 域名。
- 所有 `REPLACE_WITH_*` 占位都必须替换。
- `SUPPORT_AUTO_DISPATCH=true` 开启客服自动派单；关闭时保留管理员回复自动认领。

`IMAGE_STORAGE=local` 使用数据卷保存图片；如改七牛，填写 AK/SK/bucket，并另做对象备份。

从旧实例或非 Compose 安装迁入时，先核对旧库和附件目录，暂停写入，做最终备份并恢复到新卷。将 `DATABASE_URL` 指向卷内恢复的数据库文件，将 `IMAGE_DIRECTORY` 指向恢复的附件目录，抽查已有账号、任务和头像后再切流。空卷上的首次发布会初始化新库。

### 平台 AI 文本对话验收

阿里云模板默认关闭平台文本对话。要开放时，在服务器的 `server.env` 设置 `AI_ISOLATED_WALLET_ENABLED=true`，重新创建 API 容器使配置生效。在「后台 → AI」启用供应商连接，验证文本能力，上架模型并向目标账号授权。额度模式需给测试账号发放可用额度。免费模式另需 `AI_ISOLATED_FREE_ENABLED=true`，并配置用户限额及平台、供应商、模型预算。

用目标普通账号打开「AI 助教」并刷新目录。登录态下的 `GET /api/v1/ai/catalog` 应返回 `chat_available=true`，且 `models` 中有该账号获授权的文本模型。业务码 `40920` 表示计量通道关闭，`40321` 表示该账号没有可用文本模型。读取目录和打开历史不会发起生成。模型验证或发送新问题可能产生供应商费用。

### 3.1 现网邮箱凭证迁移

- 若现网使用 `/etc/yanshi/server.env`，其中的 `SMTP_*` 凭证不写入仓库、不贴到聊天或工单。
- 新机部署时保留现有 env 文件，只补新增变量；如果部署当天更换邮箱授权码，只替换 `SMTP_USER`、`SMTP_PASSWORD`、`SMTP_FROM`，不要覆盖 `JWT_SECRET`、`AI_KEY_ENC_SECRET` 和数据库路径。
- 切流前保持单一写入方。新机通过上线清单后，另按授权安排 DNS、旧机和旧凭据处置。
- 发信验收必须真实收到 QQ 邮箱验证码，不能以 `MAIL_CONSOLE` 或控制台打印代替。

## 4. 镜像来源

### 方案 A：阿里云 ACR（推荐）

在本地或 CI 的 Buildx 中构建并推送；不要在服务器上构建（2C2G 会拖垮生产）：

```bash
SHA=$(git rev-parse HEAD)
REGISTRY=registry.cn-hangzhou.aliyuncs.com
NAMESPACE=yanshi

docker buildx build --push --platform linux/amd64 \
  -f deploy/azure/Dockerfile.api \
  --build-arg SOURCE_REVISION="$SHA" \
  -t "$REGISTRY/$NAMESPACE/api:$SHA" .

docker buildx build --push --platform linux/amd64 \
  -f deploy/azure/Dockerfile.web \
  --build-arg SOURCE_REVISION="$SHA" \
  -t "$REGISTRY/$NAMESPACE/web:$SHA" .
```

推送前先 `docker login "$REGISTRY"`。推送后取摘要：

```bash
docker buildx imagetools inspect "$REGISTRY/$NAMESPACE/api:$SHA"
docker buildx imagetools inspect "$REGISTRY/$NAMESPACE/web:$SHA"
```

把输出中的 `Digest: sha256:...` 与仓库名拼成 `repo@sha256:...`，交给第 6 节。
仓库现有 [release-azure.yml](../../.github/workflows/release-azure.yml) 推送 GHCR 并可有条件部署 Azure。ACR 使用上面的单独构建步骤。

### 方案 B：GHCR

仅准备镜像供 ECS 手动拉取时，在合入 `main` 的最终提交标题中加入 `[images only]`。主线 CI 通过后，`Build and release Azure images` 仅推送本次提交和运行编号对应的 API 与 Web 镜像，保留现有 `:main` 标签，并跳过 Azure 部署作业。取该次运行汇总中的提交及两个摘要，分别配上 `ghcr.io/2667598938/yanshi-api@` 与 `ghcr.io/2667598938/yanshi-web@`。

如果 ECS 可稳定访问 GHCR，可使用专用只读 PAT：

```bash
sudo docker login ghcr.io -u 2667598938 --password-stdin
```

阿里云发布只使用摘要，不使用可变 tag。

## 5. 宿主 Nginx 与 TLS

已有 HTTPS 站点时，先备份当前站点配置，保留证书、续期配置和域名。在准备切流时把下方代理配置合并到现有 HTTPS 的 `server` 块，替换原有 `location /`，执行 `sudo nginx -t && sudo systemctl reload nginx`。新装 Nginx、启用站点和申请证书的步骤仅适用于首次建站。

```bash
sudo apt install -y nginx
sudo cp deploy/aliyun/nginx-host-location.conf /tmp/yanshi-location.conf
```

把 `/tmp/yanshi-location.conf` 的 `location` 合并进 `/etc/nginx/sites-available/yanshi` 的
`server { listen 80; server_name duzhi.xin; ... }`，并在 `server` 块内加：

```nginx
include /etc/nginx/snippets/yanshi-security-headers.conf;
```

然后：

```bash
sudo ln -sf /etc/nginx/sites-available/yanshi /etc/nginx/sites-enabled/yanshi
sudo rm -f /etc/nginx/sites-enabled/default
sudo nginx -t && sudo systemctl reload nginx
sudo apt install -y certbot python3-certbot-nginx
sudo certbot --nginx -d duzhi.xin --redirect
```

证书生效后确认：

```bash
curl -I https://duzhi.xin/
curl -f https://duzhi.xin/health/ready
```

不要在纯 HTTP 下验收 Secure refresh cookie 登录。

## 6. 首次发布（需你确认后执行）

先按[上线清单](../../docs/specification-baseline/management/RELEASE-CHECKLIST.md)核对卷来源、两代发布记录、配置冻结和恢复点。脚本只根据当前 `release.env` 判断缺库更新，不能把仅有上版记录、空文件或错误数据库误判为可初始化。

将获批的 40 位提交号写入 `RELEASE_SHA`，将 ACR/GHCR 的两个完整引用分别写入 `API_IMAGE` 和 `WEB_IMAGE`。命令本身带确认闸门，缺少 `YANSHI_CONFIRM_DEPLOY=YES` 会直接拒绝：

```bash
sudo env YANSHI_CONFIRM_DEPLOY=YES /usr/local/sbin/yanshi-deploy \
  "${RELEASE_SHA:?}" "${API_IMAGE:?}" "${WEB_IMAGE:?}"
```

脚本会依次：

1. 校验镜像引用是 `repo@sha256`，不接受 `:main`。
2. 校验 API 镜像内 `.release-revision` 与 web 镜像 `version.json` 都是同一 commit。
3. 预检强密钥、HTTPS 域名、QQ 邮箱登录与注册、SMTP，并确认支付为人工模式且在线扣款关闭。
4. 已有发布记录时先确认 `DATABASE_URL` 指向现有数据库，路径缺失会在停服前中止。停止 web/api 后备份该 SQLite 和本地附件，并校验恢复。迁移后若用户表为空，执行首次初始化。
5. 启动后检查 `/health/ready`，并通过宿主机代理回读 `/health/version`（API）和 `/version.json`（Web）。两处的 `source_sha` 均须等于本次提交。
6. 通过 API 再次核验：公开只有 email 渠道、注册开放、支付为 manual 且不可在线购买。
7. 记录 `/etc/yanshi/release.env`。提交或任一镜像摘要变化时更新 `previous-release.env`，重跑同一版本时保留上一版记录。

看到 `YANSHI_DEPLOY_OK <commit>` 才算部署成功。**脚本不会自动回滚数据库。**

## 7. 上线后验证

- 在外网分别访问 `https://duzhi.xin/health/version` 和 `https://duzhi.xin/version.json`，确认两个 `source_sha` 都等于本次发布的完整提交。若在切 DNS 前验收新机，使用 `curl --resolve duzhi.xin:443:新机IP https://duzhi.xin/health/version`，再用相同方式读取 `/version.json`。
- QQ 邮箱注册、验证码登录、密码登录；第三方按钮为 0。
- 非 QQ 邮箱发验证码返回 400。
- `/api/v1/commerce/products` 的 `payment_mode=manual`、`purchasable=false`。
- 上传头像，确认文件落在 `yanshi-data` 卷而不是容器临时层。
- 页脚 ICP、HTTPS、HSTS、`/health/ready` 正常。
- 备份定时器：

```bash
sudo systemctl daemon-reload
sudo systemctl enable --now yanshi-backup.timer
sudo systemctl list-timers yanshi-backup.timer
```

### 备份和隔离恢复验收

发布前备份和每日定时备份都使用 `--verify-restore`。先在备份目录内临时解压校验，成功后才轮换，最多保留 14 个正式包。按 SQLite 快照、本地附件、压缩包及临时解压副本预留空间。服务失败时检查 `journalctl -u yanshi-backup.service` 和磁盘余量。隔离恢复失败可能留下 `.zip.unverified` 供排查，不能用于回滚或挤掉旧包。定期把已验证的备份另存到受控异地存储。

演练使用已核对镜像和离线备份副本。镜像摘要从该版本发布记录读取，使用空的可写演练目录，避免复用服务卷、生产环境变量和公网。以下命令在隔离主机执行，`BACKUP_DIR` 只放演练副本，`ARCHIVE` 是包文件名，`API_IMAGE` 是已在本机的对应摘要镜像。

```bash
set -eu
: "${API_IMAGE:?}" "${BACKUP_DIR:?}" "${ARCHIVE:?}"
DRILL_DIR=$(mktemp -d)
sudo chown 10001:10001 "$DRILL_DIR"
sudo docker run --rm --pull=never --network none --read-only \
  --mount "type=bind,src=$BACKUP_DIR,dst=/backup,readonly" \
  --mount "type=bind,src=$DRILL_DIR,dst=/drill" \
  "$API_IMAGE" python scripts/restore.py "/backup/$ARCHIVE" --target /drill/restored
```

- 记录演练时间、镜像摘要、备份文件摘要、耗时和命令结果。恢复目录必须为新路径。工具核对 ZIP 清单、SQLite 完整性和外键，并依据快照复核本地附件是否存在、已知大小是否匹配。发现仍被业务引用的旧删除标记时保留文件和原标记。旧库缺少引用表而无法判断时，也要求保留文件。
- 复核恢复副本中的原房主、接任成员、管理权限及两条转让审计是否一致。抽查订单凭证、错题图片和工单附件，核对原文件摘要。缺失时停止切换，保留原包并从其他已验证副本找回。不得通过清除历史标记或删除业务记录绕过核验。
- `objects_included=false` 表示还需单独核对对象存储。七牛对象不会打包进 ZIP，应另行保留版本和备份，并在隔离环境核验可读性。演练完成后按数据保留要求处理临时副本。

## 8. 更新与回滚

更新只能使用新 commit 的新摘要，重复第 6 节。核对 `/etc/yanshi/previous-release.env` 与发布前的记录，按[回滚步骤](../../docs/specification-baseline/management/RELEASE-CHECKLIST.md#4-观察停止与回滚)验证旧版和当前库的兼容性。不兼容时在新卷恢复，禁止直接降级或覆盖现库。

## 9. LiveKit SFU（本次关闭）

两个发布脚本均拒绝开启 SFU。保持 `ROOM_SFU_ENABLED=false`，核对最终容器设置、历史房间和令牌拒绝。按[独立验收清单](../../docs/specification-baseline/management/SFU-ACCEPTANCE.md)保留 #426 与 #431 两项阻断。隔离评估使用 [LiveKit 模板](livekit.yaml.example)，不得将评估配置复制到生产。启用须另行评审、授权并变更预检。

## 10. 尚未完成的外部依赖

- SMTP 运行配置和真实发信送达待授权核验。
- 阿里云 ACR 仓库/账号（若选 ACR）。
- 微信/支付宝商户凭证、真实小额支付与退款联调（本轮明确不做）。
- 微信/QQ/GitHub 第三方登录 AppID/Secret、短信签名模板。
- 生产验收与独立审计；不能把本地冒烟当成线上验收。

`deploy/aliyun/` 只是部署准备，不代表已经部署。

- LiveKit 服务、域名/TLS 与真实多人音视频验收；代码和配置样例已准备，尚未部署。
