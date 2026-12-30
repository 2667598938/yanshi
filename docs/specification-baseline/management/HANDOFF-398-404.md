# 研时集成验收与交接 · #398 至 #404

截至 2026-12-30 00:05:55 UTC，累计代码候选为 [#404](https://github.com/2667598938/yanshi/pull/404)，分支 `test/help-search-postgres-343`，提交 `e79f3926678a6510c070738099c045f32b9f5302`。该提交包括 #398 至 #403 的代码。请按候选 SHA 审核，避免重复合入各层草稿。证据分支 `docs/acceptance-398-404` 只更新交接与验收记录。

## 基线与远端核对

- 规范基线与 main 保持在 `89aee4c75d0fcfc61aec987359e27d28b3112d67`。dev 保持在 `0cba3b48ce2f21dc10acdb94790eb444354931ce`。
- 上一次暂停交接 [#385](https://github.com/2667598938/yanshi/pull/385) 记录 #382 至 #384 的后端仍在执行。此次回读三个提交均通过 7 项 CI、PostgreSQL 迁移和 R1 身份专项。#385 是文档交接，单独核对状态快照。
- 后续 #386 至 #397 的 12 个候选全部通过上述检查。续接点为 #397 `553709696de2b8d6295673bba4e39cda9de9dce6`。本次同时更新台账中仍标为运行中的 #394 至 #396。
- #398 至 #404 各自的 GitHub 合并测试树均与对应源树一致。#404 的合并测试提交为 `fddc7ddf62314961b4fae876fad776d7162ce55a`，树为 `e78608d19f149ebcc39615071eb85ba478c28c15`。main 和 dev 的分支指针、保护设置和生产环境均未调整。

## 按候选核对的 GitHub Actions

| PR | 源提交 | 主要改动 | 主 CI | 后端通过 | Vitest 通过 | 隔离浏览器作业通过 |
| --- | --- | --- | --- | ---: | ---: | ---: |
| [#398](https://github.com/2667598938/yanshi/pull/398) | [a4cdebe8d1dc](https://github.com/2667598938/yanshi/commit/a4cdebe8d1dc216528f0191523eea548de8a617d) | 补充 PostgreSQL 迁移工作流的状态刷新事件 | [7/7](https://github.com/2667598938/yanshi/actions/runs/52633555705) | 1162 | 1448 | 46 |
| [#399](https://github.com/2667598938/yanshi/pull/399) | [263b863391c9](https://github.com/2667598938/yanshi/commit/263b863391c9dfe0f57a3c956770ac3188bcf710) | 房主转让回读、换号与旧管理操作隔离 | [7/7](https://github.com/2667598938/yanshi/actions/runs/52634508261) | 1162 | 1458 | 47 |
| [#400](https://github.com/2667598938/yanshi/pull/400) | [64c53e9308cc](https://github.com/2667598938/yanshi/commit/64c53e9308cc36a03c7212d1a91ff82e607dc57d) | 固定游客计时旧页，逐条检查混版回归 | [7/7](https://github.com/2667598938/yanshi/actions/runs/52634779093) | 1162 | 1458 | 54 |
| [#401](https://github.com/2667598938/yanshi/pull/401) | [cec30bae99bd](https://github.com/2667598938/yanshi/commit/cec30bae99bd734c4bd31aca7df472c42471d8e1) | 绑定同步冲突处理和列表刷新到原会话 | [6/7，审计失败](https://github.com/2667598938/yanshi/actions/runs/52635598819) | 1162 | 1465 | 54 |
| [#402](https://github.com/2667598938/yanshi/pull/402) | [ed624bbaacbc](https://github.com/2667598938/yanshi/commit/ed624bbaacbcc63d3e020b3520313cb87ea1e7fe) | 同编号异类副本和不明确的删除通知保留原件 | [6/7，审计失败](https://github.com/2667598938/yanshi/actions/runs/52636744919) | 1162 | 1473 | 55 |
| [#403](https://github.com/2667598938/yanshi/pull/403) | [536ebe0e8e52](https://github.com/2667598938/yanshi/commit/536ebe0e8e52db5eda084347c93f3ab850b7b8df) | 替换富文本依赖并清除审计阻断 | [7/7](https://github.com/2667598938/yanshi/actions/runs/52637217580) | 1169 | 1473 | 55 |
| [#404](https://github.com/2667598938/yanshi/pull/404) | [e79f3926678a](https://github.com/2667598938/yanshi/commit/e79f3926678a6510c070738099c045f32b9f5302) | 同时验收 SQLite 索引和 PostgreSQL 搜索 | [7/7](https://github.com/2667598938/yanshi/actions/runs/52638575742) | 1169 | 1473 | 59 |

全部候选均通过独立运行的 PostgreSQL 迁移、R1 身份 73 项、钱包与配额 5 项、Node 5 项和管理员浏览器 1 项。后端常规环境跳过的 5 项在 PostgreSQL 作业单跑，前端默认跳过的 1 项在管理员浏览器作业单跑。隔离浏览器作业也包含 API 验收。完整提交、工作流、任务编号、原始摘要及审查数量见 [交接台账](HANDOFF-REGISTER.json)。

### 审计失败与后续修复

核对 #401、#402 的原始压缩包和两份报告，唯一失败作业均为后端依赖安全审计。应用解析与所有锁定版本均报告 bleach 6.4.0 的 GHSA-g75f-g53v-794x。#403 改用 nh3 0.3.8，移除未再使用的 webencodings，保留白名单与原有严格校验。#403、#404 两组报告均无已知告警。#404 的审计压缩包 SHA-256 为 `41aae4be338ae6fc24cc436ad0efd81aaeb79ca2fe827f6280beaa2f0d15f8a1`。

### 最新候选的专项核对

- GitHub [隔离集成日志](https://github.com/2667598938/yanshi/actions/runs/52638575742/job/162894374608) 实际执行 59 项，包含游客计时当前版 8 项、旧版 7 项、转让迟到回执、异类记录共用编号时的删除保护和新增 4 项帮助与公告检查。固定计时旧版为 `bf11453b745250df9af8fd2da0fd942212fa503d`。
- #400 本地扩展复验 208 项通过。旧外部夹具初次运行时 2 项缺少存储目录参数，按 #388 的接口修正隔离夹具，实际比对文件内容及清理结果后全组通过。
- #403 的扩展回归 247 项通过，1 项在 PostgreSQL 上误用了 SQLite 虚拟表语句。#404 继续断言 SQLite FTS5 索引命中，同时验证 PostgreSQL 的查询回退路径。两种数据库各 4 项定向验收通过。
- #404 干净工作树上运行 248 项本地扩展验收，248 通过，0 跳过，8 条警告。JUnit SHA-256 为 `0e57e831b3a858ff4128fd24984adfed71f112ff8c9b9e6979894a24fd22d18c`。其中 245 项来自仓库，另 3 项使用外部回环对象存储夹具验证写入中断、引用保留、主动删除和回收。没有访问真实云存储。
- 旧版 #402 保存的 30 份合成富文本覆盖全部 29 种允许标签。用 #404 的帮助和公告读取路径及离线 Chromium 核对，结构、属性、消息摘要和重复清洗结果一致。没有使用生产文章。

## 仓库内复验

使用 Python 3.12 独立环境按 server 锁文件安装，配置本机 Chromium 和隔离 Docker。仓库内的 245 项扩展可通过以下命令运行。外部对象存储夹具的 3 项不包含在这条命令中。

```bash
export COMMERCE_ONLINE_ENABLED=false LITELLM_LOCAL_MODEL_COST_MAP=True
bash server/scripts/check_postgres_room_migration.sh --runtime app/tests/test_richtext.py \
  app/tests/test_13456_features.py \
  app/tests/test_help.py \
  app/tests/test_help_feedback.py \
  app/tests/test_help_versions.py \
  app/tests/test_notices.py \
  app/tests/test_scheduled_inbox.py \
  app/tests/test_commerce_notices.py \
  app/tests/test_sync.py \
  app/tests/test_sync_conflict.py \
  app/tests/test_sync_cursor.py \
  app/tests/test_onboarding_register.py \
  app/tests/test_profile_goal_input.py \
  app/tests/test_mistake_reasons.py \
  app/tests/test_order_coupons.py \
  app/tests/test_attachment_retention.py \
  app/tests/test_preferences.py \
  app/tests/test_preferences_contract.py \
  app/tests/test_schools.py \
  app/tests/test_attachment_recovery.py
```

## 接续与门禁

当前候选仍为草稿，独立审查数为 0。以 #404 的确切提交核对房间角色与换号、跨账号冲突、副本保留、旧版计时和富文本读写兼容。不同类型共用编号时保留原件，需核对后再处理。未对历史数据做自动归属或补偿。

GitHub 的分支摘要显示 main 受保护、dev 未受保护。详细保护规则接口返回 403，未能确认必需检查的来源和审批条件。#398 新增的迁移事件监听需进入默认分支后实测。仍需独立审计、真机、真实对象存储及正式发布前验收。未合并，未部署。
