# 四通道工作手册

[协议与路径表](../COLLABORATION-PROTOCOL.md)规定独占边界。[任务流程](NEXT-TASK.md)适用于四个并行工作树。每个任务在自己的 PR 留证，跨通道依赖用 PR 链接标记，不申请全局写入权。

`python3 tools/codex_queue.py --owner web` 可替换为 platform、backend 或 docs。过滤仅影响显示，仍检查完整队列。平台可以在 `tasks` 中登记任务。每卡含唯一 id、owner、独立 reviewer、status、完整 spec_ref 和 code_base_ref、target_branch、write_paths、depends_on。目录以斜线结尾，路径相对仓库根目录。允许同通道多个不同分支处理互不相交的路径。review 保留在审路径，blocked 停止写入。assigned 可等待依赖，working、fixing、review 和 done 要求依赖已完成且审计 SHA 匹配。done 还须本卡独审通过并绑定候选。

`history` 保留原任务和审计证据，`historical_dispatch` 与 [旧交接台账](HANDOFF-REGISTER.json)仅供追溯。原分工、工作树、历史动作均不产生新派工。旧卡待审和发布阻断仍须单独处理。
