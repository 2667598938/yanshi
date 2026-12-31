# 研时项目状态

**唯一状态入口**　2026-12-31 核对 [main](https://github.com/2667598938/yanshi/commit/2d191ee5baf13b5acb5d7f47964f453e46969cea) `2d191ee5baf13b5acb5d7f47964f453e46969cea`。新进展在此更新，逐项证据留在 PR 和 issue。变更后先刷新远端，按完整候选和基线回读。旧[项目状态](PROJECT-STATUS.md)、交接、队列和矩阵仅供追溯及核验依赖。

## 合并与发布

- [四通道 #435](https://github.com/2667598938/yanshi/pull/435) 和[主线 CI #437](https://github.com/2667598938/yanshi/pull/437) 均已合入，见 [#435 CI](https://github.com/2667598938/yanshi/actions/runs/52881837099) 和 [#437 CI](https://github.com/2667598938/yanshi/actions/runs/52885971438)。平台、后端、前端、文档按目录独占并行，目标为 main。旧 dev 停用。
- Web 已将锁文件中的 `ws` 从 8.23.1 升至 8.23.4。[前端审计](https://github.com/2667598938/yanshi/actions/runs/52889453853/job/163737634112) 通过高危门禁，仍报告两项中危。检查策略及实际保护核对见 [#343](https://github.com/2667598938/yanshi/issues/343)，状态快照不能替代正式 CI。
- [Azure 与 SFU #441](https://github.com/2667598938/yanshi/pull/441) 已合入。[隔离验收](https://github.com/2667598938/yanshi/actions/runs/52889453853/job/163737633991) 覆盖迁移前备份、缺库阻断与恢复失败。未核验生产，保持 `ROOM_SFU_ENABLED=false`，不开放 25 人付费入口。合并、独审、生产放行分别记录。

## 开放 issue

初核时的 21 项中，前端 #355、#354、#331、#322 已关闭。新增 #449 至 #454 为待验证的后端风险，尚未确认生产影响。下表列出本次核对时仍开放的 23 项。

按主责单列，联合事项在原单互链。分类不改变写入路径、验收标准或授权。实时增减核对 [GitHub 开放列表](https://github.com/2667598938/yanshi/issues?q=is%3Aissue+is%3Aopen)。

| 主责 | 跟踪 | 下一项核验 |
| --- | --- | --- |
| 平台 | [#343](https://github.com/2667598938/yanshi/issues/343) | 复核独立评审和保护规则，持续核对 PR 自动触发主 CI 与两个专项 |
| 平台 | [#367](https://github.com/2667598938/yanshi/issues/367) | 保留隔离验收证据，实际发布前另验备份、恢复和回滚 |
| 平台 | [#426](https://github.com/2667598938/yanshi/issues/426) | 固定 SDK 和资源配置，25 人全互订 1200 路首帧、跨网及长稳独立复测 |
| 平台 | [#431](https://github.com/2667598938/yanshi/issues/431) | 保持 SFU 关闭，容量签字后另行评审启用 |
| 后端 | [#449](https://github.com/2667598938/yanshi/issues/449) | 核对实收订单终止时的退款、履约和账务一致性 |
| 后端 | [#450](https://github.com/2667598938/yanshi/issues/450) | 验证 AI 商品可用性、正式价目和供应商预算 |
| 后端 | [#451](https://github.com/2667598938/yanshi/issues/451) | 用合成凭据核实退役 BYOK 后历史密钥不会自动使用 |
| 后端 | [#452](https://github.com/2667598938/yanshi/issues/452) | 验证购买和赠送不会覆盖永久会员权益 |
| 后端 | [#453](https://github.com/2667598938/yanshi/issues/453) | 复测管理员赠送的业务幂等性和独立审计 |
| 后端 | [#454](https://github.com/2667598938/yanshi/issues/454) | 核对营销领取、审核及分群写入的审计持久化 |
| 后端 | [#430](https://github.com/2667598938/yanshi/issues/430) | 跨设备保护待同步原图及解析图，联动前端重传 |
| 后端 | [#356](https://github.com/2667598938/yanshi/issues/356) | 核查所有业务引用与回收、删除和恢复边界 |
| 后端 | [#328](https://github.com/2667598938/yanshi/issues/328) | 复测对象写入、删除与数据库提交之间的中断恢复 |
| 后端 | [#234](https://github.com/2667598938/yanshi/issues/234) | 复测旧折扣券在升级后的结算兼容性 |
| 后端 | [#199](https://github.com/2667598938/yanshi/issues/199) | 核对房主转让双方确认、并发和权限 |
| 前端 | [#197](https://github.com/2667598938/yanshi/issues/197) | 核对游客过期计时和迁移重试 |
| 前端 | [#196](https://github.com/2667598938/yanshi/issues/196) | 主线逐项核对引导、梦校与历史录分 |
| 文档 | [#319](https://github.com/2667598938/yanshi/issues/319) | 核对 ROOM-09 至 12 的证据、审计与任务登记，管理区由平台回填 |
| 文档 | [#19](https://github.com/2667598938/yanshi/issues/19) | R-B1 恢复与身份绑定研究，受 HIST 阻断 |
| 文档 | [#20](https://github.com/2667598938/yanshi/issues/20) | R-B2 Owner 独立身份研究，依赖历史核验及 B1 合同 |
| 文档 | [#21](https://github.com/2667598938/yanshi/issues/21) | R-02 档案、目标及偏好研究，按依赖推进 |
| 历史 | [#18](https://github.com/2667598938/yanshi/issues/18) | 历史资产远端固定版本核验与敏感材料隔离 |
| 历史 | [#27](https://github.com/2667598938/yanshi/issues/27) | R1-01A 逐切片独立审计，不能凭已合并关闭 |

平台 4 项，后端 11 项，前端 2 项，文档 4 项，历史 2 项。#234 是 issue。#244 只读，保持开放并保留原分支，禁止作为清理分支处理。

## 仓库清理

[逐项复核与归档清单](PR-ARCHIVE-20261231.md)记录 #206 至 #243。评论后关闭 30 个 PR，当时保留 4 个。此后 [#448](https://github.com/2667598938/yanshi/pull/448) 合入成就墙，#237 已另行关闭，#240、#242、#243 仍开放。31 个标签均已回读，30 个 PR 分支和旧 dev 已删除。独有差量从归档标签提取。
