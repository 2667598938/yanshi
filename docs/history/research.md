# 历史归档与研究交接

[历史资料](README.md) · [开发顺序](../development/next.md) · [研究任务池](../specification-baseline/management/RESEARCH-BACKLOG.json) · [阻断登记](../specification-baseline/management/BLOCKER-REGISTER.json)

**先核对 [#18 的原件缺口](https://github.com/2667598938/yanshi/issues/18#issuecomment-7460536357)。** 2026-12-13 复查时四项 Issue 均开放，HIST 仍影响下游三项研究。下表用于查找材料。实际写入与任务切换以[当前协作协议](../specification-baseline/COLLABORATION-PROTOCOL.md#当前协作模式)和[中央队列](../specification-baseline/management/FOUR-CODEX-QUEUE.json)为准。旧包中的派工、权限与“未入库”等表述保留当时状态。

| 顺序 | 前置条件 | 先读什么 |
| --- | --- | --- |
| [#18 R-HIST](https://github.com/2667598938/yanshi/issues/18) 历史资产 | 按下表补原件、处置记录和固定提交回读 | [统一清单](../specification-baseline/review-archives/unified-inventory-20261202/inventory.json)与[第二轮记录](../specification-baseline/review-archives/R-HIST-round2/README.md) |
| [#19 R-B1](https://github.com/2667598938/yanshi/issues/19) 恢复与绑定 | R-HIST | [候选操作合同](../specification-baseline/review-archives/R1-01B/contracts/eight-operations.candidate.json)与[状态和锁](../specification-baseline/review-archives/R1-01B/contracts/states-locks.candidate.json) |
| [#20 R-B2](https://github.com/2667598938/yanshi/issues/20) Owner 独立身份 | R-HIST、R-B1 共享合同 | [准入条件](../specification-baseline/review-archives/R1-01B/spec/05-admission-and-delegation.md)与[候选验收](../specification-baseline/review-archives/R1-01B/contracts/runtime-acceptance.candidate.json)。Owner 协助恢复仍受阻 |
| [#21 R-02](https://github.com/2667598938/yanshi/issues/21) 档案、目标与偏好 | R-HIST、R-B2 | [准备路线](../specification-baseline/review-archives/R1-01B/spec/04-parallel-roadmap.md)与[49 条准备项](../specification-baseline/review-archives/R1-01B/contracts/R1-02-preparation.refined.json)。另查 [#196 的实际行为](../development/replay-196/profile.md) |

后三项在研究任务池中均为 `blocked`，范围为 `research_only`。[候选包](../specification-baseline/review-archives/R1-01B/README.md)中的结构检查不能签收现有产品或代替独立审查。

## 哪些数字可以复核

| 材料 | 复查结果 | 接手时还缺什么 |
| --- | --- | --- |
| 49 条归档记录 | 38 份来自[主线原件目录](../specification-baseline/review-archives/historical-originals/zips/)，另 7 份来自[第二轮回读清单](../specification-baseline/review-archives/R-HIST-round2/remote-readback-delta.json)。45 份 Git 文件的字节数和 SHA-256 均匹配 | F4-04 原 ZIP 一份，另有 3 条隔离记录待受限处置。按清单行数统计，不能用去重后的摘要数替代 |
| F4-04 | [路径映射](../specification-baseline/review-archives/path-map-F4-04.json)中的 47 条来源均与成员清单对应。目标文件的 Git 对象号、大小和 SHA-256 全部吻合 | 原件 `yanshi-F4-04-review.zip` 应为 3,831,456 字节，SHA-256 为 `9abbd7813411a3a7705e490dff5794f8e07ec1ed3fcdbc5b644a9c32c8960964`。不能以解包件或重新打包结果替代 |
| 96 条独立文件记录 | 统一清单中 78 条能按字节数和 SHA-256 关联成员。只用上述 45 份已核对父包的成员清单时为 77 条，加入 F4-04 的成员元数据后恢复为 78 条 | 第二轮另记 2 条远端 Git 对象匹配、17 条待处置。缺处置明细，不能推断这 1 条差额属于哪一组，也不能将成员关联算作独立原件回读 |
| 第二轮交付 | [摘要表](../specification-baseline/review-archives/R-HIST-round2/SHA256SUMS.txt)所列 6 项有 5 项在固定主线的对应目录且摘要一致 | 尚缺 `disposition.json` 和完整轮次交付包。按受限规则保留处置凭据，避免把受限原件写进公开材料 |

## 复查固定版本

从整理分支根目录运行[只读脚本](verify_research.py)。需要三个完整提交及其文件对象。先检查本地是否已有对应版本，仅在缺少时取回。脚本直接读取 Git 对象，不解压归档，也不执行历史版本中的程序。

```bash
(
  set -e
  for ref in 89aee4c75d0fcfc61aec987359e27d28b3112d67 \
    44b998928b7d97142bce4cc0f833376b47e954d4 \
    b0d6890084e7aafdd37fdee7c362078150bdc97a; do
    git cat-file -e "$ref^{commit}" 2>/dev/null || git fetch --no-tags origin "$ref"
  done
  python3 docs/history/verify_research.py
)
```

- [主线快照](https://github.com/2667598938/yanshi/commit/89aee4c75d0fcfc61aec987359e27d28b3112d67)提供清单和映射文件。[第二轮原主线](https://github.com/2667598938/yanshi/commit/44b998928b7d97142bce4cc0f833376b47e954d4)提供 3 份增量 ZIP，均与主线快照的副本相同。[隔离底座](https://github.com/2667598938/yanshi/commit/b0d6890084e7aafdd37fdee7c362078150bdc97a)提供另外 4 份。
- 退出 0 表示复现上述历史计数和已知缺口，HIST 仍开放。退出 1 先定位不一致的清单或摘要，退出 2 检查本地 Git 对象与命令错误。成员关联来自历史清单，本轮未重新执行 ZIP 的 CRC 检查。
- 新原件到位后单独记录来源、受限处置结论、固定提交和实际回读摘要，按[阻断登记](../specification-baseline/management/BLOCKER-REGISTER.json)逐项复查。上面的脚本固定在历史快照，无法判断后续提交是否已补齐材料。
