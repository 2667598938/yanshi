# 物理目录归档与整合执行方案

## 1. 既有架构保留
- `server/` FastAPI 实现、Alembic 迁移、服务与测试；`web/` Vue 实现、离线模块及测试；保留包根、启动脚本、依赖锁、迁移 ID 和路径依赖。
- `.github/workflows/` 持续集成及 Azure 发布；`deploy/azure` 为 README 记载的 Compose 入口，`deploy/aliyun` 和 `server/deploy` 是待核对的其他环境/非容器方式，不视为重复。
- `docs/specification-baseline/` 现行规范入口、候选合同、审计与原件；所有哈希、原始包路径和决策状态保留。不得把候选提升为批准。

## 2. 目标归类（不在未测试时直接改路径）
```
README.md
.github/workflows/
server/{app,alembic,scripts,deploy,docs}/
web/{src,tests,public,build,scripts}/
deploy/{azure,aliyun}/
docs/
  README.md
  specification-baseline/{spec,contracts,management,evidence,prototype,review-archives,validation}/
  repository-governance/
  historical/                 # 仅经引用及摘要核对的旧文档、设计和截图
  audit/                      # 整合候选，不覆盖审计专线
  incremental-remediation/    # 整合候选，保留功能与证据映射
```
`web/build/offline.js` 是已跟踪 JS 文件，不能按目录名当生成垃圾删除。旧文档目前仍被 README 引用；`server/deploy` 不与 `deploy/azure` 简单合并。

## 3. 执行顺序
1. 固定原 main、在线修复、Personal AI 审计、连续审计、隔离基础工程及其 PR；与正在工作的代理约定不并发移动文件。
2. 在线修复与 Personal AI 的交叉改动逐路径对账；保留 BYOK 与后台开关等现有能力，以批准合同为准。验收后用独立 PR 整合，不覆盖分叉工作。
3. 对全部候选移动文件建立 old->new 映射；扫描 Markdown 链接、脚本路径、工作流、Docker COPY、Python/JS 导入、测试 fixture、SHA/manifest 与文档原件引用。无法证明安全的路径不移动。
4. 分批 Git rename，并原子修复引用；历史文档原始内容、ZIP 与 blob 不变。旧链接如需兼容，显式记录，不覆盖原件。审计原件按原授权范围归档；绝不自动发布含敏感材料的包。
5. 安装锁定依赖，跑后端迁移及 pytest、前端 npm ci/test/build、离线与发布路径检查、文档链接检查；对照整理前后文件清单、blob SHA、功能/测试数量和 Git diff；检查 CI 及人工验收。
6. 远端固定提交回读所有变更及原件，再经审查合入；失败回滚整理提交而不是重置共享分支。分支归档与删除独立审批。

## 4. 完成标准
零未经批准的数据/功能删除；旧新路径映射无遗漏；归档原件哈希一致；不存在断链或路径依赖破坏；当前开发基线与责任明确；实际测试证据可核查。目录分类、文档索引和 Git 文件树盘点完成不等于物理迁移完成。
