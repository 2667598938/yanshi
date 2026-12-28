# 25 人 SFU 音视频房运行说明

音视频房现在有两种传输模式：

- `mesh`：6 人，浏览器之间点对点，沿用 `RoomMedia.vue`；
- `sfu`：25 人，媒体流经 LiveKit 转发，使用 `RoomSfuMedia.vue`。

SFU 代码已接入，但 **LiveKit 服务本身尚未部署**。没有配置时，`ROOM_SFU_ENABLED=false`，房间管理里的 25 人选项显示“未部署”，后端返回 403，不会放行。

## 1. 房间规则

- `av_room` + `media_mode=sfu` 固定容量 25；`mesh` 固定 6。
- 25 人 SFU 属 VIP 高级容量；管理员代建不受 VIP 限制，普通用户需有效 VIP 或房间审批授权。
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

## 3. 配置

`server.env`：

```dotenv
ROOM_SFU_ENABLED=true
ROOM_SFU_URL=wss://livekit.example.com
ROOM_SFU_API_KEY=...
ROOM_SFU_API_SECRET=...
ROOM_SFU_TOKEN_TTL=3600
```

`ROOM_SFU_URL` 必须是浏览器可访问的 `wss://` 地址；`ROOM_SFU_API_KEY/SECRET` 必须与 LiveKit `keys` 配置一致。部署步骤见 `deploy/aliyun/README.md` 第 9 节，示例配置见 `deploy/aliyun/livekit.yaml.example`。

## 4. 前端行为

- 只有 `room.media_mode=sfu` 且 `room.sfu_available=true` 时显示 `RoomSfuMedia`；
- 用户可主动选择“开启摄像头”或“仅开麦”，不会自动开启设备；
- 支持静音、关闭/打开画面、离开页面自动断开；
- 远端视频按参与者渲染，远端音频单独挂载；浏览器阻止自动播放时提供“点击播放研友声音”；
- 连接失败/断线显示可读错误，不伪装为已连接。

## 5. 边界

- 未做服务端录制、屏幕共享 UI、主持人强制静音、按人音量、设备选择器；LiveKit 令牌已允许 `screen_share`，但前端未暴露入口。
- 未做 LiveKit webhook、房间占用计费、自动扩缩容和多区域容灾。
- SFU 容量 25 是业务上限，真实 25 人同时推流还取决于 ECS 带宽、LiveKit 资源与 NAT/TURN 配置，必须实机验收。
- 不宣称端到端加密；LiveKit 的传输加密和 TURN 配置按部署环境单独验收。

## 6. 验证

- 后端 `app/tests/test_13456_features.py`：SFU 房容量、令牌 claims、缺少 key 时拒绝、非成员拒绝；
- 前端构建包含 `livekit-client`，`RoomSfuMedia` 组件随房间条件挂载；
- 真实 LiveKit、两台设备双向音视频、断线重连和 25 人压力测试 **尚未执行**。
