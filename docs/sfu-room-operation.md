# 25 人 SFU 音视频房运行说明

音视频房现在有两种传输模式：

- `mesh`：6 人，浏览器之间点对点，沿用 `RoomMedia.vue`；
- `sfu`：25 人，媒体流经 LiveKit 转发，使用 `RoomSfuMedia.vue`。

**当前发布必须保持 `ROOM_SFU_ENABLED=false`。** 阿里云和 Azure 的发布预检均拒绝开启。关闭时，房间管理中的 25 人选项应显示“未部署”，服务端拒绝新建、切换到 SFU 和签发 SFU 令牌。已有房间的类型不会因此改变。

## 1. 房间规则

- `av_room` + `media_mode=sfu` 固定容量 25；`mesh` 固定 6。
- 25 人 SFU 属 VIP 高级容量；管理员代建不受 VIP 限制，普通用户需通过高级容量的 VIP 校验。房间准入审批不能替代此项校验。
- 切换模式保留房间码、成员和留言；成员数超过目标容量时拒绝切换。
- SFU 房间仍使用同一套入房/审批/分享确认/踢人/解散逻辑。

## 2. 令牌接口

`GET /api/v1/rooms/{room_id}/sfu-token`：

- 要求已登录、已加入房间且分享确认有效；
- 只对 `av_room + sfu` 房间签发；
- 使用 `ROOM_SFU_API_KEY` 作为 `iss`、`ROOM_SFU_API_SECRET` 做 HS256 签名；
- `sub` 为用户 ID，`name` 为昵称，`video.room` 为 `yanshi-room-{room_id}`；
- 默认 3600 秒有效，`ROOM_SFU_TOKEN_TTL` 限制在 60 秒–6 小时；
- 返回 `{url, token, room, expires_in, max_participants}`，不返回 secret。

前端拿到令牌后直连 LiveKit；API 不转发媒体流，也不保存房间音频/视频。

## 3. 发布配置与核验

在 `server.env` 中保持以下配置。

```dotenv
ROOM_SFU_ENABLED=false
```

- 对照[阿里云预检](../deploy/aliyun/deploy.sh)和 [Azure 预检](../deploy/azure/deploy.sh)，核对候选 SHA、环境覆盖值和容器最终生效的布尔值。只记录脱敏结果，不复制环境文件或密钥。
- 在隔离环境启用 `text_room` 和 `av_room`，保持 SFU 关闭。使用合成 VIP 房主及既有 SFU 房间，核对服务端拒绝读取详情和签发令牌（HTTP 403、业务码 40310），普通文字房和 6 人 Mesh 房仍可用。
- **前端待验项**。在 [d80550e4](https://github.com/2667598938/yanshi/tree/d80550e41e1bdf30302e87bac25edeea10ec8ef6) 上，历史房间卡片和复制邀请仍有入口，详情页挂载组件时未检查可用标志。跟踪 [#459](https://github.com/2667598938/yanshi/pull/459)，在 [#462](https://github.com/2667598938/yanshi/pull/462) 的最终组合中验证 25 人选项不可用、列表提示未部署、不能通过卡片进入或复制邀请、直接访问不加载媒体组件且不自动切到 Mesh。保留真实环境独立核验。
- [容量验收 #426](https://github.com/2667598938/yanshi/issues/426) 要求固定候选在独立环境稳定收齐 1,200 / 1,200 路首帧，逐进程无缺失、无额外轨道且正常退出。详见[验收清单](specification-baseline/management/SFU-ACCEPTANCE.md)。通过后仍需按[发布条件 #431](https://github.com/2667598938/yanshi/issues/431) 单独评审和授权。下文的隔离测试步骤不适用于发布环境。

## 4. 前端行为

以下为隔离测试的功能说明。发布时保持关闭，按第 3 节验收。

- #459 的挂载条件要求已加入音视频房、`room.media_mode=sfu` 且 `room.sfu_available=true`。缺失或为假时不得挂载 `RoomSfuMedia`。
- 用户可主动选择“开启摄像头”或“仅开麦”，不会自动开启设备；
- 支持静音、关闭/打开画面、离开页面自动断开；
- 远端视频按参与者渲染，远端音频单独挂载；浏览器阻止自动播放时提供“点击播放研友声音”；
- 信令或媒体正在恢复时显示“正在重新连接…”。重连后，对仍在房间中且订阅暂时失败的轨道按原队列重试一次。设备错误与接收错误分别提示。
- 研友离开、撤回轨道或订阅恢复时清除相应接收提示。切房和关闭时取消待重试操作。已订阅、明确无权限、编码不支持或已不存在的轨道不会因为此次重连被重复请求。
- 连接失败或断开后显示具体提示。

## 5. 边界

- 已接入屏幕共享、按人音量和设备选择器，尚无服务端录制和主持人强制静音。
- 未做 LiveKit webhook、房间占用计费、自动扩缩容和多区域容灾。
- SFU 容量 25 是业务上限，真实 25 人同时推流还取决于 ECS 带宽、LiveKit 资源与 NAT/TURN 配置，必须实机验收。
- 不宣称端到端加密；LiveKit 的传输加密和 TURN 配置按部署环境单独验收。

## 6. 验证

- 后端 `app/tests/test_13456_features.py`：SFU 房容量、令牌 claims、缺少 key 时拒绝、非成员拒绝；
- 前端构建包含 `livekit-client`，`RoomSfuMedia` 组件随房间条件挂载；
- 双 Chromium 使用本机信令中断模拟重连，检查重新连接后音视频播放进度、音量和屏幕共享。该测试需要支持 WebSocket 路由的 Playwright 1.48 或更高版本。
- 本机 25 客户端环形与全互订分别记录，只有每个进程收到全部预期轨道的首帧且正常退出才算通过。#424 的四核配额环境复测全互订收到 1,078 / 1,200 路，未通过。跨设备、真实网络重连及长稳尚待验收。

## 7. 本地可复验的媒体测试

使用官方 livekit/livekit-server v1.14.1，测试镜像摘要 sha256:d5156d09b1053fd51a11d4cb568031185813044ea6a93a19363705fa270b1b3c。仅在独立本机使用下列临时配置。服务端脚本从本机专用文件读取临时值，用内存 SQLite 建立合成 VIP 成员，并通过研时 issue_token 签发。不要提供生产配置。测试额外使用隔离的 livekit 1.4.0 Python SDK、Playwright 和 Chromium，均不进入应用运行依赖。

```bash
# 已安装 server 的测试依赖，web 已 npm ci，已准备独立 livekit-server 二进制
umask 077
export LOCAL_SFU_CONFIG="$(mktemp)"
cat >"$LOCAL_SFU_CONFIG" <<EOF
port: 17880
bind_addresses: ["127.0.0.1"]
rtc:
  tcp_port: 17881
  udp_port: 17882
  node_ip: 127.0.0.1
  use_external_ip: false
  enable_loopback_candidate: true
  interfaces:
    includes: ["lo"]
keys:
  localtest: $(python -c 'import secrets; print(secrets.token_hex(32))')
EOF
livekit-server --config "$LOCAL_SFU_CONFIG" &
lkpid=$!
(cd web && exec node scripts/sfu-loopback.mjs) &
webpid=$!
trap 'kill "$webpid" "$lkpid"; rm -f "$LOCAL_SFU_CONFIG"' EXIT
cd server
export PYTHONPATH=. NO_PROXY=127.0.0.1
# 仅针对上述回环地址。确保本机 WebSocket 直连回环接口。
python scripts/check_sfu_browser.py
python scripts/check_sfu_loopback.py
LOCAL_SFU_FANOUT=all python scripts/check_sfu_loopback.py
```

浏览器路径在两个 Chromium 页面挂载实际 Vue 组件，注入本机临时令牌，使用虚拟采集设备。SDK 检查默认每人订阅下一位，all 模式每人订阅其余 24 人。校验至少一帧到达，视频为 160×90 合成色块，音频为 48 kHz 静音帧。这个检查不测清晰度、口型同步、长时间稳定性、移动端功耗或真实网络穿透。摄像头与共享屏幕分轨，屏幕不带系统音频。关闭、切房、卸载均解除媒体关联。

### #426 全互订复测

SDK 回环使用 25 个独立进程。每人发布音视频后，等待全部 24 个远端均公布双轨。全互订模式按合成成员顺序每隔 300 毫秒启动一名接收端，每人一次请求全部 48 路。所有成员保持发布，收帧窗口仍为 120 次、每次 250 毫秒。每人等待结束时固定已收到的首帧集合，之后的同步等待不计入结果。

- 环形应为 25 × 2，全互订应为 25 × 48。逐项核对发送者与音视频类型，`subscribed` 仅代表 SDK 通知。每个进程的 `missing`、`unexpected` 必须为空，最终 `worker_exitcodes` 应有 25 个零，主进程也必须正常退出。模式值拼错会拒绝执行。
- 在 #427 基线上使用同版服务端和 SDK，客户端与服务端共用 CPU 0–3，`GOMAXPROCS=2`、`TOKIO_WORKER_THREADS=2`、`RAYON_NUM_THREADS=2`、`OPENBLAS_NUM_THREADS=1`。实验版本曾收齐 1,200 路并正常退出。当前脚本环形 50/50，全互订两次分别为 1,110、1,144 路，均未通过。两次缺失均为视频。保留 #426 阻断，仍需独立环境复验。本次仅调整本机负载脚本，未改浏览器订阅行为和付费开关。
