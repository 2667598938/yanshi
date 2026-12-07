# 研时仓库开发入口

开工和恢复时先读[单执行者研发协议](docs/specification-baseline/COLLABORATION-PROTOCOL.md#当前协作模式)和[下一任务领取合同](docs/specification-baseline/management/NEXT-TASK.md)。[授权台账](docs/specification-baseline/management/AUTHORIZATION-LEDGER.json)记录生效授权，[现有中央队列](docs/specification-baseline/management/FOUR-CODEX-QUEUE.json)的 `single_writer` 记录唯一执行者、当前任务、分支和工作目录。原任务负责人、分支和审查记录保留供追溯。

开工、恢复、准备提交或切换任务时，刷新远端，核对当前任务 PR、实际候选 SHA、CI、独立审计和依赖。规范 SHA 与代码父 SHA 分别固定。每个可验证的切片提交、推送任务分支并回读，通过 PR 交付。独立审计绑定准确候选 SHA。

完成后在[交接台账](docs/specification-baseline/management/HANDOFF-REGISTER.json)留下可恢复检查点，继续下一个已批准且满足硬依赖的切片。先检查旧工作树和未提交修改，通过串行交接转移写入权。
