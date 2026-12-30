# SFU-01 LiveKit 25 人双向媒体和共享

规范 89aee4c75d0fcfc61aec987359e27d28b3112d67。直父 #283 00fb0db76f3711d5e35eed60d7af7d63b18748d5。代码 365a8f83b8054f9423a0fec5991f3d79eb88e28e。

修复 LiveKit 远端成员与取消订阅时序，补屏幕共享、分人音量及设备选择。25 个本机客户端全订阅 1200 路均收到首帧并正常退出，双 Chromium 页面通过。

原组件在真实 SDK 上抛出 undefined.size，仅呈现一块本地画面。首次 Chromium 验证停止共享后仍有三块画面，改为订阅撤销后再读取发布状态。最终 web 运行 vitest run tests/room-sfu-media.test.js 3 项通过，两个 Chromium 页面用虚拟设备验证双向视频和音频时间推进、静音、摄像头切换、40% 音量、同时共享和摄像头、停止共享、退出及仅开麦重入。宽 390，无水平溢出，页面异常 0。注入本地令牌，令牌 API 另有测试。

按 docs/sfu-room-operation.md 运行。初测本机回环代理连接失败，改为仅回环直连。服务端 v1.9.9 环形通过但有数据通道警告，改用上游 v1.14.1，Python livekit 1.4.0。单进程一次发起 1200 订阅只到达 450 路，出现协商超时。单进程分批仍慢，终止该次试验。改用五个进程各五个客户端，分开发送和接收协商，首次收齐后原生 SDK 清理崩溃。先取消订阅再依次断开，最终环形 5×10，全订阅 5×240 均通过，退出码均 0。全订阅过程中原生 SDK 报队列丢帧警告 87 条。验收到帧，不代表持续帧率或公网容量。

server 运行 pytest -q --tb=line app/tests/test_sfu_capacity.py app/tests/test_{room_type_update,room_boundaries,13456_features}.py，20 通过、1 警告，含两人并抢第 25 席，只有获准人能领令牌。Ruff 与 Prettier 通过。#283 整套后端 910 通过、4 跳过、33 警告，独立 PostgreSQL 17.12 专项 4 通过。前端分批调整之前 npm test 有 838 通过、1 跳过，独立浏览器补验通过。严格审计 83 项仍有 Pillow 13.0.0 的 CVE-2026-137940，PyPI、官方发布与 OSV GHSA-rr9w-vmjp-9cg9 未见修复版。不豁免。回退关闭 SFU 后恢复直父构建，不动历史房间。

单写入者 AUTH-OWNER-SINGLE-20261207。独审、完整 CI、严格依赖审计和生产验收未通过放行，未合并或部署。
