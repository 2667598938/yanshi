# 研时项目状态

**唯一状态入口**　2026-12-31 核对 [main](https://github.com/2667598938/yanshi/commit/df91dd29a82f6e9a693cf354da4b42d29ebd9526) `df91dd29a82f6e9a693cf354da4b42d29ebd9526`。新进展在此更新，逐项证据留在 PR 和 issue。变更后先刷新远端，按完整候选和基线回读。旧[项目状态](PROJECT-STATUS.md)、交接、队列和矩阵仅供追溯及核验依赖。

## 合并与发布

- [四通道 #435](https://github.com/2667598938/yanshi/pull/435) 和[主线 CI #437](https://github.com/2667598938/yanshi/pull/437) 是独立候选。平台、后端、前端、文档按目录独占并行，目标为 main。旧 dev 停用。
- 当前基线在 [#437 的前端审计](https://github.com/2667598938/yanshi/actions/runs/52869204737/job/163670068600) 暴露 ws 8.23.1 高危及两项中危。由 web 通道更新锁文件并回归，全绿前不合入。检查策略及实际保护核对见 [#343](https://github.com/2667598938/yanshi/issues/343)，状态快照不能替代正式 CI。
- [Azure 与 SFU #441](https://github.com/2667598938/yanshi/pull/441) 为隔离验收候选。未核验生产，保持 `ROOM_SFU_ENABLED=false`，不开放 25 人付费入口。合并、独审、生产放行分别记录。

## 21 个开放 issue

按主责单列，联合事项在原单互链。分类不改变写入路径、验收标准或授权。实时增减核对 [GitHub 开放列表](https://github.com/2667598938/yanshi/issues?q=is%3Aissue+is%3Aopen)。

| 主责 | 跟踪 | 下一项核验 |
| --- | --- | --- |
| 平台 | [#343](https://github.com/2667598938/yanshi/issues/343) | 核对全量 CI、独立评审和保护规则，前端依赖审计失败仍阻断合并 |
| 平台 | [#367](https://github.com/2667598938/yanshi/issues/367) | 复验 Azure 备份、隔离恢复与缺库阻断，核对同版 CI |
| 平台 | [#426](https://github.com/2667598938/yanshi/issues/426) | 固定 SDK 和资源配置，25 人全互订 1200 路首帧、跨网及长稳独立复测 |
| 平台 | [#431](https://github.com/2667598938/yanshi/issues/431) | 保持 SFU 关闭，容量签字后另行评审启用 |
| 后端 | [#430](https://github.com/2667598938/yanshi/issues/430) | 跨设备保护待同步原图及解析图，联动前端重传 |
| 后端 | [#356](https://github.com/2667598938/yanshi/issues/356) | 核查所有业务引用与回收、删除和恢复边界 |
| 后端 | [#328](https://github.com/2667598938/yanshi/issues/328) | 复测对象写入、删除与数据库提交之间的中断恢复 |
| 后端 | [#234](https://github.com/2667598938/yanshi/issues/234) | 复测旧折扣券在升级后的结算兼容性 |
| 后端 | [#199](https://github.com/2667598938/yanshi/issues/199) | 核对房主转让双方确认、并发和权限 |
| 前端 | [#355](https://github.com/2667598938/yanshi/issues/355) | 复验非任务冲突副本再次编辑及按版本裁决 |
| 前端 | [#354](https://github.com/2667598938/yanshi/issues/354) | 会话激活失败时禁止跨账号请求与回执 |
| 前端 | [#331](https://github.com/2667598938/yanshi/issues/331) | 核对复习时区及跨端日期边界 |
| 前端 | [#322](https://github.com/2667598938/yanshi/issues/322) | 补齐错因缓存多窗口并发回归 |
| 前端 | [#197](https://github.com/2667598938/yanshi/issues/197) | 核对游客过期计时和迁移重试 |
| 前端 | [#196](https://github.com/2667598938/yanshi/issues/196) | 主线逐项核对引导、梦校与历史录分 |
| 文档 | [#319](https://github.com/2667598938/yanshi/issues/319) | 核对 ROOM-09 至 12 的证据、审计与任务登记，管理区由平台回填 |
| 文档 | [#19](https://github.com/2667598938/yanshi/issues/19) | R-B1 恢复与身份绑定研究，受 HIST 阻断 |
| 文档 | [#20](https://github.com/2667598938/yanshi/issues/20) | R-B2 Owner 独立身份研究，依赖历史核验及 B1 合同 |
| 文档 | [#21](https://github.com/2667598938/yanshi/issues/21) | R-02 档案、目标及偏好研究，按依赖推进 |
| 历史 | [#18](https://github.com/2667598938/yanshi/issues/18) | 历史资产远端固定版本核验与敏感材料隔离 |
| 历史 | [#27](https://github.com/2667598938/yanshi/issues/27) | R1-01A 逐切片独立审计，不能凭已合并关闭 |

平台 4 项，后端 5 项，前端 6 项，文档 4 项，历史 2 项。#234 是 issue。#244 只读，保持开放并保留原分支，禁止作为清理分支处理。

## 仓库清理

[逐项复核与归档清单](PR-ARCHIVE-20261231.md)记录 #206 至 #243。评论后关闭 30 个 PR，另保留 #237、#240、#242、#243。31 个标签均已回读，30 个 PR 分支和旧 dev 已删除。独有差量从归档标签提取。
