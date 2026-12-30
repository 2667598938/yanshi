# 研时开发交接核对

针对 [#319](https://github.com/2667598938/yanshi/issues/319)，从 [#314](https://github.com/2667598938/yanshi/pull/314) 逐个核对至 [#332](https://github.com/2667598938/yanshi/pull/332)。规范 main 为 `89aee4c75d0fcfc61aec987359e27d28b3112d67`，本次代码直父为 `8b34305cc01e3855bade2534d3b827ccc687351a`，台账和工具提交为 `7fdf55ba20bbb2ef95edbd7551d27fc6b3cbd95c`。

## 核对结果

原队列 161 项和原交接 64 条均保留。补入 13 个漏记草稿、复习时区草稿和本次台账任务后，共 176 项任务、79 条交接。原有 done 69 项、review 32 项不变。75 项 blocked 包含等待父级验收或独立审查的候选。各草稿上的自测结果有重叠，不累加，不据此计算项目完成率。

[中央队列](../../management/FOUR-CODEX-QUEUE.json)和[交接台账](../../management/HANDOFF-REGISTER.json)保存完整提交号。逐项核实草稿的起点、代码提交、证据提交、变更路径及复验记录摘要。各草稿均保持开放，未见正式审查通过记录。GitHub 的 Codex task status 不能证明项目 CI 通过。[项目 CI](../../../../.github/workflows/ci.yml) 自动运行的目标分支是 main 和 dev。此批核对不代替独立复验、集成、真机或生产验证。

| 草稿 | 固定版本复验记录 | 代码提交 | 含证据的提交 |
|---|---|---|---|
| [#315](https://github.com/2667598938/yanshi/pull/315) | [ROOM-09 隔离自习室换号和重新登录后的草稿、确认框与旧心跳](https://github.com/2667598938/yanshi/blob/4900a2e64872438207ef6dc1b9faeb7b577b4a01/docs/specification-baseline/evidence/20261229-room-session-switch/README.md) | `10b4419391d7` | `4900a2e64872` |
| [#316](https://github.com/2667598938/yanshi/pull/316) | [ROOM-10 自习室共享授权到期清理与页面恢复重读](https://github.com/2667598938/yanshi/blob/3cf79cf7aedc540ca10156979981043a2383008f/docs/specification-baseline/evidence/20261229-room-sharing-expiry/README.md) | `75b2af0bdb4c` | `3cf79cf7aedc` |
| [#317](https://github.com/2667598938/yanshi/pull/317) | [ROOM-11 多端撤销共享后清除旧编辑并隔离迟到的轮询](https://github.com/2667598938/yanshi/blob/6f4a62452cad2ca869ba64ec963bb2519ba15d1a/docs/specification-baseline/evidence/20261229-room-sharing-revoke/README.md) | `69b5e34a9c65` | `6f4a62452cad` |
| [#318](https://github.com/2667598938/yanshi/pull/318) | [ROOM-12 断网时收起同伴明细，撤销共享回执丢失后只重读](https://github.com/2667598938/yanshi/blob/2c7ef65f2d1d7dd8f9ca1f68797f4d78ea2386aa/docs/specification-baseline/evidence/20261229-room-network-recovery/README.md) | `ffbb35960777` | `2c7ef65f2d1d` |
| [#320](https://github.com/2667598938/yanshi/pull/320) | [REV-D01 错题多图、仅图、粘贴和断网收录，保护跨端编辑](https://github.com/2667598938/yanshi/blob/0ad0c5d183d2310916ea46d21db84adb10e3de4e/docs/specification-baseline/evidence/20261229-mistake-photo-entry/README.md) | `bd8ae62a72ce` | `0ad0c5d183d2` |
| [#321](https://github.com/2667598938/yanshi/pull/321) | [T17 自定义错因支持离线选用、改名保留历史及账号隔离](https://github.com/2667598938/yanshi/blob/e8738d3adcbcc5ebff6d60b7cb3bf9e894f26ae5/docs/specification-baseline/evidence/20261229-mistake-reasons/README.md) | `18a103c9e86e` | `e8738d3adcbc` |
| [#323](https://github.com/2667598938/yanshi/pull/323) | [错题录入支持离线草稿、分组图片恢复与跨窗口防重](https://github.com/2667598938/yanshi/blob/0351b08a334880aba076381678dfbd6c09097095/docs/specification-baseline/evidence/20261229-mistake-local-drafts/README.md) | `67b62801e892` | `0351b08a3348` |
| [#324](https://github.com/2667598938/yanshi/pull/324) | [T18 校准八轮复习排期，防止重复确认并在重连后追补历史](https://github.com/2667598938/yanshi/blob/7b5b2300befc1d818b0aa1d947636b52ceece7a9/docs/specification-baseline/evidence/20261229-review-clock/README.md) | `43d1969e88f9` | `7b5b2300befc` |
| [#325](https://github.com/2667598938/yanshi/pull/325) | [T17 修复同账号多窗口错因覆盖及并发越限，支持断网首次进入编辑页](https://github.com/2667598938/yanshi/blob/a579d1f3c4f717912bc54e34f332ca4fab6c5b66/docs/specification-baseline/evidence/20261229-reasons-concurrency/README.md) | `33907d5bcb4d` | `a579d1f3c4f7` |
| [#326](https://github.com/2667598938/yanshi/pull/326) | [REV-T06 错题图片回执丢失重传复用原附件，避免重复占用配额](https://github.com/2667598938/yanshi/blob/ad2e82b11e286d3ee72a987e48d10225576a5268/docs/specification-baseline/evidence/20261229-mistake-upload-receipts/README.md) | `dd45c3c8b89a` | `ad2e82b11e28` |
| [#327](https://github.com/2667598938/yanshi/pull/327) | [错题编辑支持离线放大和识别稿校正，恢复旧题首轮兼容](https://github.com/2667598938/yanshi/blob/857459e3e494ce71c49c2eea514648cd0e3f4560/docs/specification-baseline/evidence/20261229-mistake-image-proofread/README.md) | `35125fd39be8` | `857459e3e494` |
| [#329](https://github.com/2667598938/yanshi/pull/329) | [REV-T37 区分现在待复习和今天稍后，支持按错因筛选](https://github.com/2667598938/yanshi/blob/b50e7e5f8c4580307561f8512a2dbeb88f8c6337/docs/specification-baseline/evidence/20261229-review-today/README.md) | `331c6ee63d33` | `b50e7e5f8c45` |
| [#330](https://github.com/2667598938/yanshi/pull/330) | [REV-T06 补齐进程中断后的附件对账、清理重试和配额保护](https://github.com/2667598938/yanshi/blob/498f7aabd2b8b4d27388ae4e3edcb5900dba08c9/docs/specification-baseline/evidence/20261229-attachment-recovery/README.md) | `c7da1222220f` | `498f7aabd2b8` |
| [#332](https://github.com/2667598938/yanshi/pull/332) | [REV-T36 复习时区](https://github.com/2667598938/yanshi/blob/8b34305cc01e3855bade2534d3b827ccc687351a/docs/specification-baseline/evidence/20261229-review-study-day/README.md) | `e1e125ded217` | `8b34305cc01e` |

## 本地验证

新增检查在原记录上检出了当前交接缺少任务编号、ROOM-09 至 ROOM-12 漏记及命令行将当前进展当作下一步的问题。修正后，下列命令均返回 0，协作工具测试共 30 项通过。

```bash
python3 tools/codex_queue.py
python3 -m unittest discover -s tools -p 'test_codex_*.py'
git diff --check 8b34305cc01e3855bade2534d3b827ccc687351a
sha256sum --check docs/specification-baseline/evidence/20261229-delivery-checkpoint/SHA256SUMS.txt
```

校验涵盖当前任务、工作目录、目标分支、规范与代码基线、下一步，以及已关联草稿的任务、交接、PR 编号、候选提交、文件路径与证据摘要。静态检查不查询远端。后续仍需按仓库入口刷新真实 PR 状态。

## 待办

本次台账变更见[草稿 #333](https://github.com/2667598938/yanshi/pull/333)。[#322](https://github.com/2667598938/yanshi/issues/322)、[#328](https://github.com/2667598938/yanshi/issues/328)、[#331](https://github.com/2667598938/yanshi/issues/331) 保留待复验，依次对应 #325、#330、#332。
