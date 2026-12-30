# AI-GW-18 · 网关管理端测试依赖整改

直接父提交为 [#266](https://github.com/2667598938/yanshi/pull/266) 的 2618eca89a811abe096a4a821a78b44097211656。规范 89aee4c75d0fcfc61aec987359e27d28b3112d67。[回读](parent-status.json) 确认 #266 为开放草稿，任务快照 1947 通过，未见正式独审或整套 CI。

## 发现及修复

[原报告](npm-audit-before.txt) 列出 6 项中危，涉及 4 个公告，均从 @vue/test-utils 2.6.0 的 js-beautify 2.0.3 进入开发依赖。保留父报告，未忽略公告，未降低审计门槛，未使用强制降级建议。仅通过 js-beautify 下的 npm overrides 指定 glob 14.0.9 与 editorconfig 所用 minimatch 11.0.28。semver 在原范围内更新至 7.8.6。6 个开发包更新、1 个开发包新增，锁文件中的根记录与 56 个非开发依赖记录未改动。

两项临时覆盖跨主版本。直接运行真实 CLI，对临时 JS 文件匹配花括号模式、读取 EditorConfig 并检查格式化结果。首次脚本误将批处理状态行当成结果，修正后显式使用 --replace 并读取临时文件，测试后的清理范围限于 mkdtemp 创建的目录。待上游声明兼容安全版本后，可在移除覆盖的独立分支重建锁文件并重复下列验证。若回退本批，需同时回退两个包文件并重新审计，原告警可能恢复。

## 复测

Node 22.24.0、npm 10.9.11，与仓库 CI 的 Node 22 主版本一致。已有依赖要求使用至少 22.22.2 的 22.x。命令在 web 运行。

```sh
npm ci --no-fund --no-audit
npm audit --registry=https://registry.npmjs.org
npm audit --omit=dev --registry=https://registry.npmjs.org
npm ls glob minimatch semver
node ../docs/specification-baseline/evidence/20261228-ai-admin-test-security/check-toolchain.mjs
npm test -- --maxWorkers=3
npm run build
AI_ADMIN_BROWSER=1 AI_ADMIN_PYTHON=python3 AI_ADMIN_CHROMIUM=/usr/bin/chromium node_modules/.bin/vitest run tests/ai-admin-browser.test.js
```

浏览器测试使用装有项目依赖、pytest、Playwright 的 Python，已安装经验证的 Pillow 13.0.0 回补。接口与浏览器仅访问隔离本机服务。npm 两次扫描均为 0 项，依赖树和 CLI 通过。该结论不涉及 Python 依赖或供应商可用性。

Node 内建测试 5 通过，Vitest 139 个测试文件通过、1 个条件跳过，834 项通过、1 项跳过。模拟环境包含本机 3000 端口拒绝连接日志。构建退出 0，保留产物大小和动态导入警告。在构建后显式运行之前跳过的仓库 Chromium 用例，原始超时配置下 1280 和 390 像素流程均通过。Pillow native 重验及 pip check 通过。上批遗留的 PostgreSQL 套接字和锁文件在确认已无容器占用后清理。

## 远端门禁

核对 [#255 至 #266](parent-status.json) 的直接父链与远端分支，12 个均为开放草稿，取得 12 份成功的任务快照，正式 PR 审查均为零。CI 及 PostgreSQL 迁移工作流的自动 PR 分支过滤为 main、dev，当前堆叠分支只触发快照。完整工作流应在精确交付头另行核对 workflow_dispatch 事件。部署验收脚本只使用临时运行器、回环地址和测试镜像。生产发布工作流限制在 main。本次未改动工作流或生产设置。

AI-GW-06 至 10 在队列中仍待审。AI-GW-11 至 18 受前序依赖限制，候选开发和合成测试可推进，禁止以本地复核代替项目正式独审。尚需核验 Pillow 公开修复版本、天翼输出及视觉合同差异、678 异名映射和两家真实实扣。腾讯权益未实证。不重放历史失败。

## 最终 PostgreSQL 复测

21c8bae，独立 PostgreSQL 17.12 容器，网络关闭，Unix 套接字，空库迁移至 051e0f7d3c86。使用 AI_WALLET_TEST_DATABASE_URL 与 YANSHI_TEST_POSTGRES_URL 指向两个隔离的合成数据库，按用例分 schema。在 server 执行 python -m pytest -q -n 3 --tb=line app/tests/test_ai_{supplier_budget,wallet_statement_regression,wallet_statements,free_quota_postgres,gateway_failover,provider_failure_evidence}.py，84 通过、8 警告。测试和容器清理退出 0。包括与前批重叠的用例。见 [结果摘要和日志哈希](test-results.json)。
