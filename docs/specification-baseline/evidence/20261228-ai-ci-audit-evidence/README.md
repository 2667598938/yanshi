# AI-GW-19 · 将依赖扫描与后端测试分开运行

直接父提交为 [#267](https://github.com/2667598938/yanshi/pull/267) 的 3846e60bda9c5cdeec38caf156f8a9fa318bef42，规范基线 89aee4c75d0fcfc61aec987359e27d28b3112d67。上轮任务快照 1948 通过，未见项目独立审查。详见 [GitHub 作业及制品核对](parent-results.json)。

## 触发原因

[CI 724](https://github.com/2667598938/yanshi/actions/runs/52260871718) 为手动触发，结论 cancelled。前端、任务队列和临时容器验收三项通过。后端 Pillow native 与迁移检查通过，pytest 日志末尾记录 771 passed, 3 skipped, 29 warnings in 1127.18s，但 GitHub 在 20 分钟作业上限取消测试步骤，后续扫描与上传跳过，未生成报告。不能以 pytest 日志代替 CI 作业结论。[迁移 85](https://github.com/2667598938/yanshi/actions/runs/52260879201) 另行通过，已下载并验证 ZIP 哈希，JUnit 1 项通过。

## 变更与验证

- 后端时限对齐仓库已有提交 c6513355d740be158199c4f87c083a7ac452fc43 的 35 分钟。保留原测试、迁移、native、依赖哈希和失败判定，不裁剪测试。
- 新增独立的 backend-audit 作业，无 needs 依赖，运行固定 pip-audit 2.10.1 严格扫描原始完整锁文件。保留报告上传及缺失报告即失败的规则，未忽略任何漏洞。单独取消整条工作流、安装失败或扫描服务不可用仍可能无法生成报告。发布需完整工作流通过。
- 在 checkout 根目录用安装了 PyYAML 的 Python 运行本目录 verify_ci.py。原版因缺少 backend-audit 失败，新版通过，Ruff 通过。验证脚本也在临时修改的独立目录拒绝了允许失败、跳过审计、忽略漏洞和缩减测试范围的配置。回退本次改动将恢复串行审计和超时风险。
- 本地严格复查 83 个依赖，退出 1。Pillow 13.0.0 仍命中 CVE-2026-137940，无修复版本。原始 JSON SHA-256 为 3ea41c63afdec360cd8e1d1904fb4ced21d88227dd3bb93d1f7b5685e9d90e12，和 [AI-GW-15](../20261228-ai-pillow-backport/audit.json) 一致。
- 主分支摘要显示受保护，但详细保护 API 返回 403。不能确认新增检查被列为必需检查。未修改任何保护设置。验证脚本须使用正常 Python，勿启用 -O。正式 CI、发布和独审仍须分别核对。
