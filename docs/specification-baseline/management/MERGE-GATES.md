# main 合并检查 · #343

## 实测与边界

2026-12-31 以 `df91dd29a82f6e9a693cf354da4b42d29ebd9526` 为基线。GitHub Actions 列出的 CI、PostgreSQL migrations、R1 identity acceptance 和 Codex task status 均为 active。旧规则下 [#435](https://github.com/2667598938/yanshi/pull/435) 的 `31bd0105c88b20323871275eafef09da35e5eaac` 自动触发 [CI](https://github.com/2667598938/yanshi/actions/runs/52869002096) 与[状态快照](https://github.com/2667598938/yanshi/actions/runs/52869002109)，路径过滤漏掉两个专项。运行链接只标记触发，最终结论看对应 SHA 的作业。

GitHub REST `branches/main` 返回 protected=true，required_status_checks.enforcement_level=off，contexts 和 checks 均为空。可见 rulesets 列表为空。管理接口 `branches/main/protection` 返回 403，连接器不支持直接读 `rules/branches/main`。完整审核人数、来源绑定、最新基线和讨论解决要求未核实，不能推断无需审核。未修改远端保护。以下是项目要求，并未证明 GitHub 强制执行。

## 正式候选

一任务一 PR，目标 main。opened、synchronize、reopened、ready_for_review 和 edited（含改投）均触发。标题或正文编辑也会触发，更新进度宜用评论。CI 和迁移覆盖 main/dev，R1 继续覆盖所有目标分支。三个正式工作流在 PR 上均无路径豁免，代价是非主线也会多跑专项。保留原 push、手动入口和诊断范围。GitHub 冲突、跳过指令或待批准运行等导致缺失时阻断合并。

| 工作流 | 同版必须成功的检查 |
| --- | --- |
| CI | 后端测试、后端依赖安全审计、前端构建、Linux容器部署验收、隔离 PostgreSQL 与浏览器回归、前后端格式与静态检查、四人任务队列与审查规则 |
| PostgreSQL migrations | legacy-room-migration |
| R1 identity acceptance | isolated-postgres |
| Codex task status | snapshot 仅报告，不能抵扣以上九项 |

1. 读取 PR 号、head、base、临时合并提交、草稿与冲突状态。按实际 SHA 和 PR 关联读取 Actions、作业与重跑次数。记录跳过和失败，不能用其他分支、旧基线或手动快照填补。关联变化须重新验证。R1 手动代理预演与容量诊断另记。
2. 运行 `python3 tools/codex_pr_status.py PR号` 和 `python3 tools/codex_merge_gate.py PR号 --expect-head 完整候选SHA --expect-base 完整基线SHA`。核对保护、有效规则、必需检查来源、独立复审与未解决讨论。拒绝访问要明示，不能用作者自查代签或绕过实际保护。
3. 保存 PR 与运行链接、候选和基线 SHA、作业结论、独审和未验证项。合并前刷新，确认授权及全部适用检查成功。用 merge commit 锁定 head；无生产授权时标题加 `[images only]`。回读合并提交父节点、树和 main 上的检查。独立记录发布前备份、恢复、回滚、业务与生产验收。
