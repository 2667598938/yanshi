# Azure Ubuntu 24.04 部署与恢复

> **备选部署路径。** 当前目标是[阿里云 ECS Compose](../aliyun/README.md)。本文保留 Azure 维护和 #367 回归说明。以下均为方案假设，实际环境按[上线清单](../../docs/specification-baseline/management/RELEASE-CHECKLIST.md)复核。未明确获批不得运行发布命令、开启部署或调整 DNS。

参考规格为 4vCPU/16GiB/64GiB，使用宿主 Nginx、Certbot、duzhi.xin 证书、限定来源的 SSH 和 SQLite 单 worker。模板账号上限为 100。

流向：浏览器HTTPS → **已有宿主Nginx** → `127.0.0.1:18080` → web容器 → api容器8000 → 持久卷/可选七牛/SMTP/获批的供应商。容器不发布80/443或api8000，既有证书与续期保留。

## 发布前门槛

- 任务分支经 PR 进入 main；等待main的完整CI，不部署移动分支或失败提交。CI包括依赖审计、单元测试、迁移、镜像构建、Nginx配置、代理、安全头、生产密码登录、重启、卷与备份恢复。
- Python直接版本在`server/requirements.txt`，完整解析与文件哈希在`server/requirements.lock`。安装用`pip install --require-hashes -r requirements.lock`；更新直接版本后，在干净Python3.12环境重新生成hash lock并验证Linux/Windows。cryptography已固定50.0.2，旧46.0.3密文有兼容测试。不要单独在服务器临时升级依赖。
- Action固定完整commit，API与web制品记录digest。[release-azure.yml](../../.github/workflows/release-azure.yml) 跟随 main 的 CI。无生产授权时合并标题须含 `[images only]`，仅推送带 SHA 和运行编号的镜像。允许晋级时即使部署关闭也会更新 GHCR 的 `:main` 标签。部署还要求 `DEPLOY_ENABLED=true`。构建与部署均检查 main 是否过期。Azure 脚本不检查阿里云确认变量。
- 当前私有仓库规则集功能受GitHub套餐限制，保护能力需核对；保持私有并限制写权限，默认先人工发布。无需为此公开仓库。不要把存在CI等同于强制合并门禁。

## 1. 检查服务器，不覆盖现有站点

```bash
cat /etc/os-release
uname -m
df -h
sudo ss -lntp
sudo nginx -t
sudo certbot certificates
sudo systemctl list-timers --all
command -v docker || true
sudo systemctl status docker --no-pager || true
```

本机查看`sudo nginx -T`，找到真正生效的duzhi.xin站点并备份。不要把完整环境文件、私钥或密码贴到Issue/聊天。确认18080未占用；如果已有旧yanshi.service或其他业务，先确认数据位置，不能两个启动器写同一SQLite。

检查宿主到 GHCR、Docker 镜像源、Azure 管理端点、SMTP 和获批供应商的出站访问。延迟、地域权限与邮件端口须从实际服务器验收。

## 2. 安装Docker（确认未安装且无冲突后）

使用[Docker官方Ubuntu仓库](https://docs.docker.com/engine/install/ubuntu/)，不卸载已有运行时或改动Nginx。

```bash
sudo apt-get update
sudo apt-get install -y ca-certificates curl
sudo install -m 0755 -d /etc/apt/keyrings
sudo curl -fsSL https://download.docker.com/linux/ubuntu/gpg -o /etc/apt/keyrings/docker.asc
sudo chmod a+r /etc/apt/keyrings/docker.asc
echo "deb [arch=amd64 signed-by=/etc/apt/keyrings/docker.asc] https://download.docker.com/linux/ubuntu noble stable" | sudo tee /etc/apt/sources.list.d/docker.list > /dev/null
sudo apt-get update
sudo apt-get install -y docker-ce docker-ce-cli containerd.io docker-buildx-plugin docker-compose-plugin
sudo systemctl enable --now docker
sudo docker version
sudo docker compose version
```

Compose需2.30+，支持`env_file.format: raw`。保持SSH白名单，不额外开放18080/8000；不能把`127.0.0.1:18080:8080`改为公网绑定。Docker管理命令使用sudo，不默认授予普通账号docker组权限。

## 3. 安装控制文件与配置

通过现有SSH/SCP，把已验收发布版本的`deploy/azure/`传到服务器。从该目录执行：

```bash
set -eu
sudo install -d -m 0755 /opt/yanshi
sudo install -d -m 0700 /etc/yanshi
sudo install -d -o 10001 -g 10001 -m 0700 /var/backups/yanshi
sudo install -m 0644 compose.yaml /opt/yanshi/compose.yaml
sudo install -m 0750 deploy.sh /usr/local/sbin/yanshi-deploy
sudo install -m 0750 backup.sh /usr/local/sbin/yanshi-backup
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
' < server.env.example
```

新库用两次`openssl rand -hex 48`生成独立JWT_SECRET与AI_KEY_ENC_SECRET；在服务器填写，不提交Git或镜像。填真实管理员强密码、SMTP授权码。默认使用卷内本地存储，选用七牛时再配私有 bucket 与地域，替换全部REPLACE_WITH。raw文件直接写字面值，无包围引号。公开登录只开放 QQ 邮箱验证码、密码和 QQ 邮箱注册；生产必须配置 SMTP 后注册才会真正开放，账号上限100，SFU 关闭。

容器以10001身份读写卷`yanshi-data`，新卷自动继承镜像内目录所有权；不要改卷名或用`down -v`删除数据。root文件系统只读，临时文件在受限tmpfs。备份目录所有者必须10001，否则备份会失败。

### 如果保留现有数据

先停旧服务写入，生成并校验旧库备份。在新环境恢复`database.sqlite`及`uploads/`到隔离目录/卷，改数据库文件名为配置中的`prod.sqlite`并核对10001所有权。保留每条附件原object_key、storage_backend与目录层级；代码已按每条附件实际后端读取、给AI传图和回收，允许旧local图片与新qiniu上传并存。备份也包含遗留本地图片，远端对象仍需独立备份。

保留原加密主密钥；旧AI_KEY_ENC_SECRET为空时使用的加密材料是旧JWT_SECRET（或原data/jwt.key），应把该原值安全填入新AI_KEY_ENC_SECRET。不能给旧数据库随意换一把主密钥。先隔离验证密文与图片，再切正式卷。发布脚本对已有SQLite先备份；首次seed幂等，不覆盖已有账号密码，但保留的ADMIN_EMAIL应与原管理员对应。

不在首次发布脚本自动导入任何本地预览数据，不会清空服务器卷。不要在用户仍写入时直接复制SQLite主文件而漏掉WAL，应使用一致性快照。

### 发布前核对数据库

`ROOM_SFU_ENABLED=false` 是当前发布条件。Azure 和阿里云均拒绝开启，见[独立容量验收](../../docs/specification-baseline/management/SFU-ACCEPTANCE.md)。

发布期间冻结宿主配置和卷映射。脚本在停服前后及迁移前比对 server.env 与 compose.yaml 的摘要，不输出摘要或配置内容。配置变化、数据库父目录缺失或经符号链接间接访问均会中止。已有文件要求本次备份命令退出成功并输出完整的“隔离恢复校验通过”行。旧镜像如无此回执，先在隔离环境核验兼容性。保存本次备份、恢复输出和版本号，服务停写后的失败不自动启动旧版。

更新宿主脚本时要一起替换 `yanshi-deploy` 和 `yanshi-backup`。单独更新 API 镜像不会替换宿主脚本。发布预检使用迁移和备份读取的 `Settings().database_url`，支持卷内绝对路径的 SQLite 文件，例如 `sqlite:////var/lib/yanshi/prod.sqlite` 或 `sqlite:////var/lib/yanshi/custom.sqlite`。文件所在目录应已创建，并允许容器用户 10001 访问。内存库、SQLite URI、文件符号链接、卷外路径和其他数据库后端不适用此发布流程。

- 在 `release.env` 或 `previous-release.env` 存在时，配置的库缺失、为空或没有任何应用表时，脚本会在停服前中止更新。先核对配置、卷和原库，禁止通过移除发布记录或新建空库绕过检查。
- 已有库须包含研时账号、官方事件的基础字段，且 Alembic 版本表必须有且仅有一条当前镜像迁移链中的完整版本号。首次导入支持从初始版本 `b964f68e6489` 起的已迁移旧库。无版本、未知版本或结构不符时，在停服前拒绝。请先在隔离副本核实来源和迁移历史，切勿直接改写版本号。预检不能区分结构和版本相同的两份研时库，仍须核对卷和备份来源。
- 首次空卷允许初始化。首次导入已有文件、日后更新均先停写并对实际配置的数据库做快照，在隔离目录恢复校验通过后才进入迁移。若此时失败，服务可能已停，须先核实故障、数据库版本和恢复点，再决定重启原版本或恢复。保留日志和故障包。
- Linux 容器 CI 通过 `ci-preflight.sh` 在断网、只读根文件系统和临时卷内运行发布控制脚本。测试模拟 Compose 调用、迁移入口和健康探针，实际运行数据库预检、快照、恢复和附件回读。后续 Compose 冒烟另行执行真实迁移和服务启动。

## 4. 获取镜像并首次发布

GitHub构建job使用GITHUB_TOKEN推GHCR。服务器拉私有镜像时，使用专用、限期、仅`read:packages`的PAT classic，通过`sudo docker login ghcr.io --username 2667598938 --password-stdin`输入。不要把Token写进命令参数、仓库或工作流正文；限制root Docker凭据文件权限并轮换，条件允许时使用凭据助手。[官方认证说明](https://docs.github.com/en/packages/working-with-a-github-packages-registry/working-the-container-registry)。

仅在 Azure 人工发布获批后使用。保持 `DEPLOY_ENABLED` 未设置或为 false。从 GitHub 摘要取得完整 `RELEASE_SHA` 和两个含 `sha256:` 前缀的摘要 `API_DIGEST`、`WEB_DIGEST`。

```bash
sudo /usr/local/sbin/yanshi-deploy "${RELEASE_SHA:?}" "${API_DIGEST:?}" "${WEB_DIGEST:?}"
curl --fail http://127.0.0.1:18080/health/ready
sudo docker compose --env-file /etc/yanshi/release.env -p yanshi -f /opt/yanshi/compose.yaml ps
```

必须出现`YANSHI_DEPLOY_OK <commit>`。脚本会检查生产模式、域名、强密钥、配置与依赖。另按上线清单核验两端版本、QQ 邮箱登录、注册、人工支付和在线购买关闭。已有库先停写备份，再迁移；首次seed不会在发布日志打印管理员密码。发布有短维护窗口，失败不自动倒退数据库，保留日志等待处理。

字段完整的预检不能证明bucket私有、SMTP送达或AI服务可用，首次发布还必须走真实业务验收。

## 5. 接入已有Nginx和HTTPS

将`nginx-host-location.conf`合并进**现有duzhi.xin的443站点**：保留listen/server_name/证书路径/Certbot管理部分；替换已有同名location /，不要重复定义，也不要添加第二套冲突的80/443站点。已有client_max_body_size只保留一份有效配置。80端口及ACME挑战路径按原方案保留。

www建议在现有HTTPS站点重定向到`https://duzhi.xin$request_uri`，使账号、本地库和Cookie统一在主域。按现有server块结构合并，不盲目新建冲突站点。主域PUBLIC_ORIGIN与CORS保持示例值。

```bash
sudo nginx -t
sudo systemctl reload nginx
curl --fail https://duzhi.xin/health/ready
curl -I https://duzhi.xin/index.html
curl -I https://duzhi.xin/sw.js
curl -I https://www.duzhi.xin/
sudo ss -lntp
```

nginx -t失败不reload。核对静态安全头、SPA深链接、缺失assets返回404、index/sw不缓存旧版本、SSE逐段输出；不要用纯HTTP判断生产Secure Cookie登录是否正常。

Nginx1.24按传统add_header继承规则处理；容器每个带独立缓存头的location均include安全头，不使用新版add_header_inherit。[官方继承规则](https://nginx.org/en/docs/http/ngx_http_headers_module.html)。API仅在专属Compose网络内，信任此网络的web代理；不要给api另开宿主端口或接入不可信容器。[可信代理说明](https://fastapi.tiangolo.com/advanced/behind-a-proxy/)。

## 6. 备份、日志与恢复

```bash
sudo install -m 0644 yanshi-backup.service /etc/systemd/system/yanshi-backup.service
sudo install -m 0644 yanshi-backup.timer /etc/systemd/system/yanshi-backup.timer
sudo systemctl daemon-reload
sudo systemctl enable --now yanshi-backup.timer
sudo systemctl start yanshi-backup.service
sudo journalctl -u yanshi-backup.service -n 40 --no-pager
sudo systemctl list-timers yanshi-backup.timer
sudo docker compose --env-file /etc/yanshi/release.env -p yanshi -f /opt/yanshi/compose.yaml logs --tail 100 api web
df -h
```

每日UTC03:15左右备份，与发布共用锁。定时任务同样在隔离恢复校验成功后轮转，保留最近14份备份。容器日志各10MB×3轮转；仍需监控64GiB盘空间、备份失败和证书续期。不要运行全局volume prune清空间。

备份时按数据库快照核对仍有效的本地附件。对象缺失或实际写入字节数与已登记大小不符时，备份退出失败，保留之前的备份。ZIP 清单记录实际写入包内的字节数和 SHA-256。

有现存数据库的发布会在迁移前，以 `backup.py --verify-restore` 将当次备份恢复到备份盘上的隔离目录，校验文件清单、SQLite 完整性和外键。确认通过后才登记可用备份并执行保留策略。校验失败会中止发布并以 `.zip.unverified` 保留故障包。备份盘需要能额外容纳一次展开的快照和本地附件。

本机备份不能覆盖磁盘损毁，需要复制到独立存储；七牛远端对象不在SQLite包内，需要另外配置版本保留/独立备份。加密主密钥单独安全保管。

恢复用`server/scripts/restore.py`，先校验路径、哈希、SQLite完整性/外键，并仅恢复到新目录；使用隔离卷/端口和原密钥验证。Docker内可运行`python scripts/restore.py <挂载的包> --target <新目录>`。不要覆盖运行中的库；恢复演练成功后才算备份可用。

当前/上版的commit和镜像digest分别记录在`/etc/yanshi/release.env`与`previous-release.env`。兼容代码回退可用旧digest重新发布；不兼容数据库迁移必须停写，在新卷恢复上版备份及必要对象后验证切换。不要自动alembic downgrade；恢复点之后的新增数据会受影响，应先确认。发布脚本失败不会自动把旧镜像接到已迁移数据库。

带构建版本的镜像可以通过站点 `/health/version` 和 `/version.json` 分别回读 API 和 Web 实际镜像内的 `source_sha`。发布验证时将两个 SHA 与工作流摘要及主机 `release.env` 对照。镜像未携带版本时返回 `null`，旧镜像可能没有该入口。

## 7. Azure 自动部署条件（另需授权）

保留SSH白名单，采用[Azure OIDC](https://learn.microsoft.com/en-us/azure/developer/github/connect-from-azure-openid-connect)+[VM Run Command](https://learn.microsoft.com/en-us/azure/virtual-machines/linux/run-command)。需要VM Agent正常、出站443可达Azure管理端点。

1. Azure联邦信任subject限定`repo:2667598938:yanshi:ref:refs/heads/main`；权限限定这台VM的读取与RunCommand能力，不授予订阅Owner。此能力能在VM执行高权限脚本，应保护仓库写权限。
2. GitHub仓库Secrets设置AZURE_CLIENT_ID/AZURE_TENANT_ID/AZURE_SUBSCRIPTION_ID；Variables设置AZURE_RESOURCE_GROUP/AZURE_VM_NAME。业务Key只留服务器env，不进入GitHub变量。
3. 首次手动部署、七牛/SMTP/AI、恢复演练通过后，才把DEPLOY_ENABLED设为true。模板不依赖当前私有套餐不支持的受保护environment。若以后改为受保护production环境，须同步修改workflow和OIDC subject。
4. main最新成功CI→依赖审计/构建→按两个digest调用发布脚本→预检/备份/迁移/ready→验证成功标记。GitHub和VM双重串行锁，CLI返回0仍需匹配服务器成功标记。Azure身份配置、真实供应商与生产业务尚需实际服务器验收，CI不会创建云资源或自动填写密钥。

## 首次业务验收

密码登录/刷新/退出及邮件找回；管理员创建成员；账号/VIP不自动入房；好友房间邀请、房主审批、共享确认和跨房间隔离；两设备计时独占、暂停、跨页共学、后台暂离/90秒离线；隐私后端隔离；七牛题图/解析/相册跨设备；已授权的 AI 模型、SSE、历史及学习摘要；重启数据持久、备份与隔离恢复。电脑和手机都要实测。

CI中的生产冒烟只在GitHub临时runner使用伪配置，不调用真实七牛、SMTP或收费模型，不代表上述真实环境验收已经完成。

## #367 隔离回归记录

2026-12-31 在 `df91dd29a82f6e9a693cf354da4b42d29ebd9526` 的 API 源码上挂载本次部署脚本。构建临时挂载系统 CA，保留依赖哈希校验。测试镜像 ID 为 `sha256:74a8e2abce71ba320d1dc833da5b3219a62d9cdca1c5e566e152867790fcdd48`，仅用于本机。按 [ci-smoke.sh](ci-smoke.sh) 的无网络、只读根目录及 tmpfs 参数执行 [ci-preflight.sh](ci-preflight.sh)，退出 0，共 33 次发布断言，7 次额外恢复回读（含失败后的原包复核）。

| 场景 | 合成数据结果 |
| --- | --- |
| 首次无文件、首次零字节文件 | 前者允许初始化，后者先校验备份，两者均进入迁移和初始化入口 |
| 默认库、自定义旧库 | 实际恢复 marker 分别为 prod 和 custom，附件原字节一致 |
| 仅余上版记录且缺库、空库、错误库、卷外、链接、非 SQLite、SFU 强开 | 停服前拒绝 |
| I/O 错误、空成功输出、外键恢复失败 | 停写后未进入迁移，原可恢复包不变，外键失败保留隔离故障包 |
| 备份后配置漂移 | 当次快照可读，迁移被拒绝 |

本轮默认库备份 SHA-256 为 `abda05013d6e1f12df7ee37fde27d0923abe3a9052243aedbdbdab8d3ba39d16`，首次自定义库备份为 `634522a0b5f11259715912e9081ea21f944677757f3f34765ab0b01e5dd68de7`。快照含时间，重跑摘要会变化。临时卷随测试销毁，不上传数据库。结果仅覆盖隔离脚本，真实主机和生产恢复未验收。
