# 25 人 SFU 独立复测

**#493 在本机未再出现 SIGABRT。#426 容量验收未通过。** 保持 #431 的 `ROOM_SFU_ENABLED=false`，不开放 25 人付费入口。两次全互订成功不能抵消第一次缺帧。没有测试公网、真机、多地域、重连或长稳，也没有发布授权。

## 输入与操作

- [#505](https://github.com/2667598938/yanshi/pull/505) 候选 `c8b4b490c526c98db0c6d770b3421be79bc5dc05`，代码父 `786372545a53f28ac1028c20eb3ee1156de94ac3`，Git 树 `017514fd096f43838b10cdc31164ba365ea29f8e`。使用独立工作树，未修改脚本、订阅节奏、超时或进程退出断言。日期为 2027-01-01（北京时间）。
- CPython 3.12.14，LiveKit Server 1.14.1，官方镜像 `sha256:d5156d09b1053fd51a11d4cb568031185813044ea6a93a19363705fa270b1b3c`。按 [#505 的复测步骤](https://github.com/2667598938/yanshi/pull/505) 使用上游 Python SDK `eea5437dd61e4ea604990ae67e9cb9da4a2d702c` 与 FFI 0.20.0。源码自报版本仍为 1.4.0，不能用同名已发布 wheel 替换。下载包与动态库的 SHA-256 分别通过 `4a0a1a9fc2250715dea141c3f281bff8a4f54995c127460d3f3478c77e6649dd` 和 `9e93ded9900e44af6f9792a0aa17cc4e47345582cbb19368f939521b23051507` 校验。
- 每轮独立使用 `taskset -c 0-3 unshare -Urn`，无默认路由。服务端只监听 127.0.0.1，使用[回环配置](../../../sfu-room-operation.md)，临时配置权限 0600，结束即清理。内存 SQLite 与合成身份、音视频。GOMAXPROCS、TOKIO_WORKER_THREADS、RAYON_NUM_THREADS 均为 2，OPENBLAS_NUM_THREADS 为 1。未将 SDK 加入应用依赖。
- 首轮只有 lo。libwebrtc 将两个回环地址过滤掉，25 个客户端均在 connect 阶段失败。后续每轮在同一个隔离命名空间增设一对不接网桥的虚拟网卡，给客户端提供本机候选地址。配置后核对没有默认路由。服务端和脚本均未改动。

```bash
ip link set lo up
ip link add local0 type veth peer name local1
ip addr add 192.0.2.1/24 dev local0
ip link set local0 up
ip link set local1 up
test -z "$(ip route show default)"
```

在候选 server 目录运行 `python -m pytest -q app/tests/test_sfu_native_logging.py app/tests/test_sfu_loopback.py`，19 项通过。独立设置上述 SDK 和临时回环服务后，分别运行 `LOCAL_SFU_FANOUT=ring python scripts/check_sfu_loopback.py` 与 `LOCAL_SFU_FANOUT=all python scripts/check_sfu_loopback.py`。逐轮独立保存标准输出、错误和退出码，禁止以批处理外层进程状态判定通过。原生日志可能含连接细节，不入库。

## 结果

| 轮次 | 快照成员 | 订阅通知 | 收到首帧 | 未订阅 / 超时 / 多余 | 子进程退出 0 / 1 | 主进程 |
| --- | ---: | ---: | ---: | --- | --- | ---: |
| 仅 lo 环形 | 0 | 未测 | 未测 | 连接失败 | 0 / 25 | 1 |
| 增设网卡后环形 1–5，每轮 | 25 | 50 | 50 | 0 / 0 / 0 | 25 / 0 | 0 |
| 全互订 1 | 25 | 1200 | 1193 | 0 / 7 / 0 | 18 / 7 | 1 |
| 全互订 2 | 25 | 1200 | 1200 | 0 / 0 / 0 | 25 / 0 | 0 |
| 全互订 3 | 25 | 1200 | 1200 | 0 / 0 / 0 | 25 / 0 | 0 |

全互订 1 的接收方 13、16、19、21、23、24、25 均缺 22 号视频首帧，错误阶段为 `check_frames`。每轮均有探针及 25 个工作进程的 26 条 FFI 释放日志。仍有 unknown FFI handle 警告，成功环形每轮 50 条，成功全互订每轮 1200 条。未见 panic、SIGABRT 或退出 -6。此结果仅覆盖固定上游源码及库的原生日志路径，不能证明所有在途回调均安全退出。保留 [#493](https://github.com/2667598938/yanshi/issues/493) 跟踪上游版本及回调生命周期。

## 同步 #456 后的第二批复测

2027-01-01（北京时间）核对 [#505 新头](https://github.com/2667598938/yanshi/commit/b3b2ee50e0d1790996d63fb6c3085b67d0ad6127) 和主线 `8ae86a46451117c29fd306bb0ea90f062c9f9914`。与上批候选逐树比对，`server` 树完全相同。新头完整树 `c3bcc53f083b4fb16dd76d741a1360b6fccb0b5b`。重新从该候选独立运行 19 项脚本测试和 8 轮媒体复测。沿用上面的配置、虚拟网卡、版本、超时和隔离策略。没有调整订阅并发，也没有丢弃失败轮。

| 轮次 | 成员和发布轨道核对 | 订阅通知 | 收到首帧 | 子进程退出 0 / 1 | 主进程 |
| --- | --- | ---: | ---: | --- | ---: |
| 环形 1–5，每轮 | 通过 | 50 | 50 | 25 / 0 | 0 |
| 全互订 1 | 通过 | 1200 | 1198 | 23 / 2 | 1 |
| 全互订 2 | 5 号未完成，另 24 个进程同步等待失败 | 未进入计数 | 未进入计数 | 0 / 25 | 1 |
| 全互订 3 | 8、21 号未完成，另 23 个进程同步等待失败 | 未进入计数 | 未进入计数 | 0 / 25 | 1 |

全互订 1 的 24 号缺 16 号视频、25 号缺 5 号视频，均在 `check_frames` 阶段超时。后两轮先有 `roster_or_publications` 的 RuntimeError，其余为 `roster_barrier`，没有形成可用于统计首帧的完整样本。不能记成接收 0 路，也不能用环形结果抵扣。脚本测试 19/19 通过。每轮均有 26 条释放记录，无 panic、SIGABRT 或 -6 退出。最新一批全互订 0/3 通过，[#426](https://github.com/2667598938/yanshi/issues/426) 继续阻断。需分别复核发布就绪与首帧，不作公网容量推断。
