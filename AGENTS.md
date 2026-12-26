# 研时开发入口

1. 阅读[开发地图](docs/development/modules.md)、[单执行者协议](docs/specification-baseline/COLLABORATION-PROTOCOL.md#当前协作模式)和[当前任务](docs/specification-baseline/management/NEXT-TASK.md)。核对[授权](docs/specification-baseline/management/AUTHORIZATION-LEDGER.json)与[队列](docs/specification-baseline/management/FOUR-CODEX-QUEUE.json)中的 `single_writer`。历史四人分工只用于追溯。
2. 开工、恢复、提交和切换任务前核对本地改动、远端分支、候选 SHA、PR、CI、审计和依赖。分别固定规范与代码父提交。通过串行交接转移写入权，保留其他人的未提交修改。
3. 按[贡献指南](CONTRIBUTING.md)验证每个独立变更，通过任务分支推送并回读，通过 PR 交付。在[交接台账](docs/specification-baseline/management/HANDOFF-REGISTER.json)登记可恢复检查点，后续只领取已有授权且满足依赖的工作。
4. 独立审计绑定准确候选提交。自测、独立审计、合并和上线分别记录。原始资料按[历史索引](docs/history/README.md)检索。
