# 研时开发交接 · #415 至 #425

截至 2026-12-30 08:20 UTC，请在 [#425](https://github.com/2667598938/yanshi/pull/425) 的 `d95d13ab3a4a0de24270a173934f8f4dfc116380` 上做独立审查。11 个草稿依次累计，均指向 dev，均无审查记录。自动检查共 110 项通过。25 人全互订未达标，身份受限容量尚无有效结果。发布状态保持阻断。

- 接续 [#414](https://github.com/2667598938/yanshi/pull/414) 的 `c1972e58aaf0f86b244ba0b8c19901eb2876d311`。规范基准 main 为 `89aee4c75d0fcfc61aec987359e27d28b3112d67`，集成基准 dev 为 `0cba3b48ce2f21dc10acdb94790eb444354931ce`。
- 每份草稿的模拟合并双亲分别是该 dev 基准和表中提交，文件树与该候选一致。#425 的模拟合并提交为 `f01257e4fedc21bd09a81e97d988f9a708708918`，树为 `d5526fb35a7f7a3661a1ce5716a680573b45c2ca`。
- 交接分支 `docs/acceptance-415-425` 仅登记验收记录，以 `fix/sfu-subscription-reconnect` 为基线。代码审查与容量验证均绑定 #425。后续若提交或基线变化，重新核对。避免依次合入各层累计草稿。

## GitHub Actions

每行含主 CI 7 项、迁移 1 项、身份 1 项和协作快照 1 项。已按候选提交和工作流回读结果。表中计数为远端作业数，以下专项用例数取自本机自测。

| 草稿 | 本次增量 | 提交 | 工作流 |
| --- | --- | --- | --- |
| [#415](https://github.com/2667598938/yanshi/pull/415) | 已发布活动的历史私有图片与后台换图 | `2c95d369c3ca7646f7b6c12888529621d9fbe8b2` | [主 CI](https://github.com/2667598938/yanshi/actions/runs/52658109344) · [迁移](https://github.com/2667598938/yanshi/actions/runs/52658109339) · [身份](https://github.com/2667598938/yanshi/actions/runs/52658109369) · [快照](https://github.com/2667598938/yanshi/actions/runs/52658109321) |
| [#416](https://github.com/2667598938/yanshi/pull/416) | 纯文字错题副本 | `99bcafb7d00f0f263add39818cf00a70b32094ef` | [主 CI](https://github.com/2667598938/yanshi/actions/runs/52658725028) · [迁移](https://github.com/2667598938/yanshi/actions/runs/52658725074) · [身份](https://github.com/2667598938/yanshi/actions/runs/52658725118) · [快照](https://github.com/2667598938/yanshi/actions/runs/52658725174) |
| [#417](https://github.com/2667598938/yanshi/pull/417) | 图片回收、会话隔离与本机引用 | `ddbfeb7dfab190f81fcf7fbcfce33266a7e5a705` | [主 CI](https://github.com/2667598938/yanshi/actions/runs/52659348899) · [迁移](https://github.com/2667598938/yanshi/actions/runs/52659348898) · [身份](https://github.com/2667598938/yanshi/actions/runs/52659348897) · [快照](https://github.com/2667598938/yanshi/actions/runs/52659348938) |
| [#418](https://github.com/2667598938/yanshi/pull/418) | 已上传的错题题图与解析图 | `a3cf9e90aa888547f198846b1730e059f76faa21` | [主 CI](https://github.com/2667598938/yanshi/actions/runs/52660146469) · [迁移](https://github.com/2667598938/yanshi/actions/runs/52660146478) · [身份](https://github.com/2667598938/yanshi/actions/runs/52660146514) · [快照](https://github.com/2667598938/yanshi/actions/runs/52660146502) |
| [#419](https://github.com/2667598938/yanshi/pull/419) | 未上传的本机错题原件 | `2539374e4911433b3c9f0d644adcd67336a52841` | [主 CI](https://github.com/2667598938/yanshi/actions/runs/52660704935) · [迁移](https://github.com/2667598938/yanshi/actions/runs/52660705030) · [身份](https://github.com/2667598938/yanshi/actions/runs/52660704967) · [快照](https://github.com/2667598938/yanshi/actions/runs/52660704993) |
| [#420](https://github.com/2667598938/yanshi/pull/420) | 专注时长、学习日与删除 | `74e3c91dd176131262c56bde07003c54c7b9dfb5` | [主 CI](https://github.com/2667598938/yanshi/actions/runs/52661004313) · [迁移](https://github.com/2667598938/yanshi/actions/runs/52661004304) · [身份](https://github.com/2667598938/yanshi/actions/runs/52661004285) · [快照](https://github.com/2667598938/yanshi/actions/runs/52661004357) |
| [#421](https://github.com/2667598938/yanshi/pull/421) | 偏好与资料逐字段核对 | `17e4ba9601d69471ce1e0e120fa9d18beda815c1` | [主 CI](https://github.com/2667598938/yanshi/actions/runs/52661869451) · [迁移](https://github.com/2667598938/yanshi/actions/runs/52661869665) · [身份](https://github.com/2667598938/yanshi/actions/runs/52661869452) · [快照](https://github.com/2667598938/yanshi/actions/runs/52661869465) |
| [#422](https://github.com/2667598938/yanshi/pull/422) | 七类同修订副本与并发提交 | `95f9d2ade6c1ba491e6a93dc2c41755a50d3d786` | [主 CI](https://github.com/2667598938/yanshi/actions/runs/52662770812) · [迁移](https://github.com/2667598938/yanshi/actions/runs/52662770596) · [身份](https://github.com/2667598938/yanshi/actions/runs/52662770644) · [快照](https://github.com/2667598938/yanshi/actions/runs/52662770881) |
| [#423](https://github.com/2667598938/yanshi/pull/423) | 云端对照与新增原图保护 | `01e00c7d76f4772b2540179458617af203984d60` | [主 CI](https://github.com/2667598938/yanshi/actions/runs/52663580829) · [迁移](https://github.com/2667598938/yanshi/actions/runs/52663580781) · [身份](https://github.com/2667598938/yanshi/actions/runs/52663580838) · [快照](https://github.com/2667598938/yanshi/actions/runs/52663580823) |
| [#424](https://github.com/2667598938/yanshi/pull/424) | 重开暂缓的冲突与同名任务差异 | `9fc37f157d1daa49624c7c32298c54459b81b125` | [主 CI](https://github.com/2667598938/yanshi/actions/runs/52704942383) · [迁移](https://github.com/2667598938/yanshi/actions/runs/52704942385) · [身份](https://github.com/2667598938/yanshi/actions/runs/52704942371) · [快照](https://github.com/2667598938/yanshi/actions/runs/52704942468) |
| [#425](https://github.com/2667598938/yanshi/pull/425) | 共学信令和媒体恢复 | `d95d13ab3a4a0de24270a173934f8f4dfc116380` | [主 CI](https://github.com/2667598938/yanshi/actions/runs/52706653008) · [迁移](https://github.com/2667598938/yanshi/actions/runs/52706653120) · [身份](https://github.com/2667598938/yanshi/actions/runs/52706653225) · [快照](https://github.com/2667598938/yanshi/actions/runs/52706653047) |

## 核心场景和边界

- #354、#356 旧活动不再展示引用的个人附件。后台可清空或替换图片。回收前复核会话、错题、待发队列和本机 AI 草稿。另一设备尚未同步的引用仍不可见。#423 在隔离 PostgreSQL 上复测活动换图、附件写入中断和回收竞态。
- #355 核对任务、科目、时间节点、错题、专注、偏好和资料。修订不一致、原件不匹配或操作在途时保留副本。#424 在 SQLite 与隔离 PostgreSQL 分别通过 3 项和 8 项浏览器回归。另一设备抢先写入后，收到 409，在图片加载失败时暂缓，从「我的 → 数据与关于 → 重新核对同步冲突」重开，复核图片后提交并回读第 3 版。
- SFU-01 暂时失败的订阅在重连后按原队列重试。撤权、撤回和明确不支持的轨道不重订。#425 使用两个 Chromium 页面和虚拟设备断开一端信令，恢复后核对播放进度、40% 音量、屏幕共享和纯音频重入。

## #425 本机回归

- 前端 1,652 项通过，含 104 项房间检查。Node 5 项、后端房间专项 20 项与管理规则 82 项通过。管理员流程另设 `AI_ADMIN_BROWSER=1`，在 390 与 1280 像素宽度分别通过。手机宽度为浏览器模拟。
- 在 PostgreSQL 17.12 运行 `bash server/scripts/check_postgres_room_migration.sh --runtime` 并指定专项。第一组 149 项覆盖房间与管理、同步、附件保留与恢复。第二组 137 项覆盖帮助、反馈、公告、院校、偏好、客服、错因、优惠券、退款到期和 AI 摘要等。按测试文件与用例名核对，两组无重合。仅适用 SQLite 的未完成上传降级保护单列 1 项通过。部分检查使用模拟服务和函数级断言。
- R1 身份迁移、回滚、重放通过。服务端 73 项、浏览器 22 项、另选的 Nginx 代理 2 项通过。两次包装脚本在清理属主不同的空目录时返回 1，临时数据库和目录已清理。历史 48 项均有通过的关联用例，T19、T23、T41、T48 维持部分覆盖。#27 仍需独立审查。

## 未通过和待外部验收

1. **共学容量**。LiveKit v1.14.1、Python SDK 1.4.0、合成媒体。#423 环形 25 人首次收齐 50 路后进程异常退出，复跑两次收齐且正常退出。原脚本 `server/scripts/check_sfu_loopback.py` 设 `LOCAL_SFU_FANOUT=all` 后，#424 收到 1,078/1,200 路首帧，#425 两种 CPU 调度下分别为 1,135 和 981 路。均失败。单机记录中有 CPU 限流，根因未定。需分离转发服务与负载机，保持 25 人、每人双轨和 1,200 路全收齐的标准，再做真机跨网复验。
2. **身份容量**。运行 `rebuild/r1-01a/tests/run_identity_capacity.sh` 时，无特权 Docker 未取得子容器资源限额，实测 4 核、16 GiB。脚本拒绝采用该结果。须在实际生效的 2 核、2 GiB 隔离环境中复测 T32、T35。
3. **独立审查和权限**。#343 当前可见 main 已保护，读取保护明细返回 403。必需检查来源与审批人数待管理员核实。未修改保护规则、合并、发布或进行真实交易。真实七牛中断恢复、商户支付及退款、部署环境备份恢复仍需相应测试环境及独立验收。
4. **领取范围**。按 [领取合同](NEXT-TASK.md)，#18 至 #21 仍需核准实施及交接材料。#208 考公入口保留既有占位。接续时刷新远端、核实任务授权和依赖，按审查反馈整改。保留历史审查与发布门禁。

## 本机验收摘要校验值

下列 SHA-256 对应随交接提供的脱敏摘要。仓库仅登记校验值和远端工作流链接。用例明细保存在单独的证据包中。

| 文件 | SHA-256 |
| --- | --- |
| `checks.json` | `72e9b6fb638ec4e15fd6b60fb840fc74669e6e68ed4d8c5b3a6465a0c84ea3c8` |
| `fullsfu.tsv` | `a43889f01f91b9048e020de163aad0faad1188fb3a8e672912f6ee02f16f7a68` |
| `sfucap.tsv` | `66e70c0054c88fd26f4caada93b63868f1e35e4b3297f4112c73d1667bc497f9` |
| `pgfinal425.tsv` | `f49d43e82ce2417345ed4fe0a6cd53cd37fd0d0040704acf01550e3af5e12346` |
| `pgmodules425.tsv` | `53f862ab13864b9a56d4eafe4b5a2edd55a73a782493dcba031d56088c4d5380` |
| `identity-tests.tsv` | `8b497f92929163eb9f4c878fba003e9b3d56b21c558584219309a7214806b9f6` |
| `sfu-25.txt` | `04a5fede4d877a6dc850720eb232d1bc5ef4684599387449653f83f13e60629d` |
| `identity-capacity.txt` | `d8c0afd181aa170ca6df9ed333a2d518219df0b3911f12c7388eff4cac5f9199` |
