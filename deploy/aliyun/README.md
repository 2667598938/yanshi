# 阿里云 ECS 部署（研时 yanshi）

> **当前状态：部署资产已准备，尚未执行任何阿里云发布。**
> 必须等全部开发完成、你明确确认后，才运行带 `YANSHI_CONFIRM_DEPLOY=YES` 的发布命令。
> 本目录不会自动登录 ECS、不会自动拉线上流量、不会自动改域名解析。

适用目标（沿用仓库已记录的阿里云实例；如换机请替换 IP/域名）：

- ECS 2 核 2G / Ubuntu 24.04 / 公网 IP `139.196.205.43`
- 域名 `duzhi.xin`，已在阿里云备案；同厂商换机只需改解析
- 浏览器 HTTPS → 宿主 Nginx → `127.0.0.1:18080` → web/api 容器
- SQLite 单 worker，数据与 uploads 在 Docker volume `yanshi-data`。api 只能有一个实例：compose 固定 `container_name`+`replicas: 1` 使 `--scale api=2` 直接失败，应用启动时另取数据卷文件锁，第二个进程会拒绝启动。不要绕过这两道约束。
- `ENVIRONMENT` 只接受 `development|test|production`（大小写不敏感），拼错启动即报错；生产启动时应用层还会校验 JWT/AI 密钥强度（≥48 字符且相互独立）、`MAIL_CONSOLE=false`、HTTPS origin、支付非 sandbox 等不变量，手动 `docker compose up` 绕过发布脚本也拦得住。

## 硬性发布门槛

1. 代码已合并到 `main`，CI 通过；部署使用 **commit + 镜像 digest**，禁止 `:main`、`:latest`。
2. 真实 SMTP 已配置，QQ 邮箱验证码可真实送达。
3. 生产环境保持：`AUTH_PASSWORD_ONLY=false`、`AUTH_CHANNELS=email`、`AUTH_EMAIL_DOMAINS=qq.com`、`REGISTRATION_OPEN=true`。
4. 微信/QQ/手机号/GitHub 默认不加入 `AUTH_CHANNELS`；没有凭证和真实联调不启用。
5. `COMMERCE_PAYMENT_MODE=manual`、`COMMERCE_ONLINE_ENABLED=false`；真实扣费/退款联调另行确认。
6. 你本人确认后，才执行第 6 节。
7. 合并 `main` 前确认仓库变量 `DEPLOY_ENABLED` 未开启（开启时 `release-azure.yml` 会自动部署 Azure，与本门槛冲突）。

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
sudo apt install -y ca-certificates curl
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
sudo install -d -m 0755 /opt/yanshi
sudo install -d -m 0700 /etc/yanshi
sudo install -d -o 10001 -g 10001 -m 0700 /var/backups/yanshi
sudo install -m 0644 deploy/aliyun/compose.yaml /opt/yanshi/compose.yaml
# 现网已有 /etc/yanshi/server.env 时绝不覆盖；先备份，再按需迁移 SMTP 凭证。
if [ -f /etc/yanshi/server.env ]; then
  sudo cp -a /etc/yanshi/server.env "/etc/yanshi/server.env.bak.$(date +%Y%m%d%H%M%S)"
else
  sudo install -m 0600 deploy/aliyun/server.env.example /etc/yanshi/server.env
fi
sudo install -m 0750 deploy/aliyun/deploy.sh /usr/local/sbin/yanshi-deploy
sudo install -m 0750 deploy/aliyun/backup.sh /usr/local/sbin/yanshi-backup
sudo install -m 0644 deploy/aliyun/yanshi-backup.service /etc/systemd/system/
sudo install -m 0644 deploy/aliyun/yanshi-backup.timer /etc/systemd/system/
sudo install -m 0644 deploy/aliyun/security-headers.conf /etc/nginx/snippets/yanshi-security-headers.conf
```

部署资产（compose.yaml、deploy.sh、backup.sh）必须取自与发布 commit 相同的仓库版本，不要混用旧资产配新镜像。保留现网 env 时逐行核对：compose 以 raw 格式读取，值不要带引号；并确认新增变量 `FEATURES`（含 `av_room`）、`SUPPORT_AUTO_DISPATCH=true`、`COMMERCE_*`、`ROOM_SFU_*` 已补齐，预检会拦截缺失。

编辑 `/etc/yanshi/server.env`，至少替换：

- `JWT_SECRET`、`AI_KEY_ENC_SECRET`：各运行一次 `openssl rand -hex 48`，两个值必须不同。
- `ADMIN_EMAIL`、`ADMIN_PASSWORD`：管理员账号，密码至少 12 位。
- `SMTP_HOST`、`SMTP_PORT`、`SMTP_USER`、`SMTP_PASSWORD`、`SMTP_FROM`：现网服务器已有则在部署时迁移；更换邮箱授权码只改这组变量。
- `PUBLIC_ORIGIN`、`CORS_ORIGINS`：必须为同一个 HTTPS 域名。
- 所有 `REPLACE_WITH_*` 占位都必须替换。
- `SUPPORT_AUTO_DISPATCH=true` 开启客服自动派单；关闭时保留管理员回复自动认领。

`IMAGE_STORAGE=local` 使用数据卷保存图片；如改七牛，填写 AK/SK/bucket，并另做对象备份。

### 3.1 现网邮箱凭证迁移

- 现网服务器 `/etc/yanshi/server.env` 里的 `SMTP_*` 凭证不写入仓库、不贴到聊天或工单。
- 新机部署时保留现有 env 文件，只补新增变量；如果部署当天更换邮箱授权码，只替换 `SMTP_USER`、`SMTP_PASSWORD`、`SMTP_FROM`，不要覆盖 `JWT_SECRET`、`AI_KEY_ENC_SECRET` 和数据库路径。
- 旧服务器先保持运行；新机 `health/ready` 和真实验证码发送通过后，再切 DNS/停旧机，最后在邮箱服务商侧吊销旧授权码。
- 发信验收必须真实收到 QQ 邮箱验证码，不能以 `MAIL_CONSOLE` 或控制台打印代替。

### 3.2 数据场景确认（发布前必答）

先确认是同机同卷升级还是换机迁移，二者步骤完全不同：

- **同机同卷**：现有 `yanshi-data` 卷里就是生产 SQLite 与附件，直接走第 6 节；脚本停服后自动备份并校验恢复。
- **换机/新卷**：卷是空的时脚本会 seed 出一个只有管理员的空站。必须先在旧机用 `yanshi-backup` 生成备份 zip，传到新机后恢复到数据卷（附件一并，属主 10001），验证用户表非空与附件可读，再走第 6 节。恢复只能到不存在的目录，禁止覆盖正在使用的数据库文件。
- 发布前在服务器上确认：`docker volume inspect yanshi-data`、`ss -ltnp` 查 18080 占用、没有旧 systemd 服务在写同一 SQLite（双写会损坏数据）。

## 4. 镜像来源

### 方案 A：阿里云 ACR（推荐）

在本地或 CI 的 Buildx 中构建并推送；不要在服务器上构建（2C2G 会拖垮生产）：

```bash
test -z "$(git status --porcelain)" || { echo "工作区不干净，先提交或清理再构建"; exit 1; }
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
仓库现有 `release-azure.yml` 只构建 GHCR；ACR 沿用上面的手工/CI 构建，不新增自动部署工作流。

### 方案 B：GHCR

如果 ECS 可稳定访问 GHCR，可使用专用只读 PAT：

```bash
sudo docker login ghcr.io -u 2667598938 --password-stdin
```

阿里云发布只使用摘要，不使用可变 tag。

## 5. 宿主 Nginx 与 TLS

先只配 HTTP 站点，域名解析指向新 ECS 后再申请证书。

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

从 ACR/GHCR 摘要复制完整引用。命令本身带确认闸门，缺少 `YANSHI_CONFIRM_DEPLOY=YES` 会直接拒绝：

```bash
sudo env YANSHI_CONFIRM_DEPLOY=YES /usr/local/sbin/yanshi-deploy \
  <40位commit> \
  registry.cn-hangzhou.aliyuncs.com/yanshi/api@sha256:<api摘要> \
  registry.cn-hangzhou.aliyuncs.com/yanshi/web@sha256:<web摘要>
```

脚本会依次：

1. 校验镜像引用是 `repo@sha256`，不接受 `:main`。
2. 校验 API 镜像内 `.release-revision` 与 web 镜像 `version.json` 都是同一 commit。
3. 在生产配置上做预检：强密钥、HTTPS 域名、QQ 邮箱登录/注册、SMTP、人工支付关闭。
4. 停止 web/api，按 `DATABASE_URL` 备份数据卷中的实际 SQLite 和本地附件，并校验恢复。迁移后每次都执行幂等 seed：只补缺失的系统配置键、会员 SKU、内置院校，不覆盖 DB 内运营配置/已改价格/上下架状态，管理员仅在该邮箱账号不存在时创建、不重置现有管理员密码；中断后可重跑。注意：若管理员账号被删除，下次发布 seed 会按 env 重新创建该账号。
5. 启动并检查 `/health/ready`。
6. 通过 API 再次核验：公开只有 email 渠道、注册开放、支付为 manual 且不可在线购买。
7. 记录 `/etc/yanshi/release.env` 与上一版 `previous-release.env`。

看到 `YANSHI_DEPLOY_OK <commit>` 才算部署成功。**脚本不会自动回滚数据库。**

## 7. 上线后验证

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
sudo systemctl start yanshi-backup.service   # 立即手动跑一次
sudo journalctl -u yanshi-backup.service -n 50 --no-pager
```

本地备份无异地副本与失败告警，另行配置 OSS/异地下载并定期演练恢复；注意磁盘空间（本地保留 14 份备份加历次镜像）。

## 8. 更新与回滚

更新只能使用新 commit 的新摘要，重复第 6 节。旧摘要和旧 commit 保存在 `/etc/yanshi/previous-release.env`。

失败/回滚按阶段处理（脚本不会自动回滚，停服后失败服务保持停止）：

1. **预检或拉镜像失败**：现网未停服，修因后重跑。
2. **已停服、迁移未完成/失败**：不要换旧镜像；确认发布前备份 zip 可用，优先修因后用同一组 digest 重跑（备份与 seed 均可重跑）。
3. **已迁移且旧代码兼容当前 DB revision**：用 `previous-release.env` 的 commit 与双 digest 重跑第 6 节命令回滚。
4. **已迁移且不兼容**（旧镜像不认识新 revision，alembic 与 readiness 都会卡住）：停写，用发布前备份 zip 恢复到新卷/新目录，验证完整性与附件后切换；恢复点之后的新数据会丢失。禁止盲目 `alembic downgrade`，禁止覆盖现网 `server.env`。
5. 回滚后同样核验 `/health/ready`、email-only、支付 manual 与真实登录，并让 `release.env` 与实际运行版本一致。

## 9. LiveKit SFU（25 人音视频，可选）

未部署 LiveKit 时保持 `ROOM_SFU_ENABLED=false`，25 人 SFU 选项在房间管理里会显示“未部署”，不会放行。

若启用：

1. 在独立域名（例如 `livekit.duzhi.xin`）配置 TLS，反代到 `127.0.0.1:7880`；安全组只额外放行 `7881/tcp` 与 `50000-50100/udp` 给 LiveKit，`7880` 只给本机 Nginx。
2. 复制 `livekit.yaml.example` 到 `/etc/yanshi/livekit.yaml`，替换 `REPLACE_WITH_LIVEKIT_API_KEY/SECRET`；用固定 digest 的 `livekit/livekit-server` 启动，不要用 `:latest`。
3. 在 `/etc/yanshi/server.env` 同步：
   `ROOM_SFU_ENABLED=true`、`ROOM_SFU_URL=wss://livekit.duzhi.xin`、`ROOM_SFU_API_KEY`、`ROOM_SFU_API_SECRET`（与 LiveKit keys 完全一致）。
4. 先在测试房用两台设备验证入房、双向音视频、静音、关闭画面、断线重连与 25 人容量；通过后再打开生产入口。

## 10. 尚未完成的外部依赖

- SMTP 凭证已在现网运行服务器，部署时迁移/更换；真实发信送达尚未验收。
- 阿里云 ACR 仓库/账号（若选 ACR）。
- 微信/支付宝商户凭证、真实小额支付与退款联调（本轮明确不做）。
- 微信/QQ/GitHub 第三方登录 AppID/Secret、短信签名模板。
- 生产验收与独立审计；不能把本地冒烟当成线上验收。

`deploy/aliyun/` 只是部署准备，不代表已经部署。

- LiveKit 服务、域名/TLS 与真实多人音视频验收；代码和配置样例已准备，尚未部署。
