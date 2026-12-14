# 错题与同步代码对照

[历史目录](README.md) · [代码入口](../development/modules.md) · [原始预检](../four-codex/codex-3/4C-LEARN-013-review-migration-preflight.md) · [测试命令](#复测命令)

原始预检里的相对行号随代码变动而偏移。例如“编辑表单”第 131 行在主线已是删除图片，保存入口在第 139 行。“通用冲突用例”从第 60 行移到第 115 行。下表保留原行号，另用固定提交链接打开实际代码范围。原始预检保持原样。

[旧基线 b2959abf](https://github.com/2667598938/yanshi/commit/b2959abf7d47d07dc93c8bf9f2879da830404f5b) 来自 [#61](https://github.com/2667598938/yanshi/pull/61)。[主线 89aee4c7](https://github.com/2667598938/yanshi/commit/89aee4c75d0fcfc61aec987359e27d28b3112d67) 与 [#236 候选 9a89aa82](https://github.com/2667598938/yanshi/commit/9a89aa829fca8bf29982ea04f6562b4abd1bd34e) 取自 2026-12-12 的盘点。原预检中 17 处代码引用涉及 13 个文件。“同主线”表示 #236 的该文件与主线 Git 对象一致。三个不同的文件是 `mistakes.js`、`MistakeEditView.vue` 和 `engine.js`。

## 旧错题转换和上传

先看旧格式是否仍在，再查待发队列和已保存批次。主线的旧日期转换先写本地、后入队。#236 在同一写事务中重读、转换并入队。若更早的版本已经转换日期却丢失队列，仍需核对云端记录，详见[复测限制](../development/regression-2026-12-12.md#已有候选修复)。

| 读写位置 | 原引用行 | 旧基线 | 主线 | #236 |
| --- | ---: | --- | --- | --- |
| 账号数据库 `createDb` | 32 | [37–68](https://github.com/2667598938/yanshi/blob/b2959abf7d47d07dc93c8bf9f2879da830404f5b/web/src/db/index.js#L37-L68) | [36–67](https://github.com/2667598938/yanshi/blob/89aee4c75d0fcfc61aec987359e27d28b3112d67/web/src/db/index.js#L36-L67) | 同主线 |
| 旧日期迁移 `migrateRows` → `loadRows` | 16 | [17–30](https://github.com/2667598938/yanshi/blob/b2959abf7d47d07dc93c8bf9f2879da830404f5b/web/src/stores/mistakes.js#L17-L30) | [17–33](https://github.com/2667598938/yanshi/blob/89aee4c75d0fcfc61aec987359e27d28b3112d67/web/src/stores/mistakes.js#L17-L33) | [17–40](https://github.com/2667598938/yanshi/blob/9a89aa829fca8bf29982ea04f6562b4abd1bd34e/web/src/stores/mistakes.js#L17-L40) |
| 编辑和新建 `save` | 131 | [122–150](https://github.com/2667598938/yanshi/blob/b2959abf7d47d07dc93c8bf9f2879da830404f5b/web/src/views/MistakeEditView.vue#L122-L150) | [139–172](https://github.com/2667598938/yanshi/blob/89aee4c75d0fcfc61aec987359e27d28b3112d67/web/src/views/MistakeEditView.vue#L139-L172) | [149–189](https://github.com/2667598938/yanshi/blob/9a89aa829fca8bf29982ea04f6562b4abd1bd34e/web/src/views/MistakeEditView.vue#L149-L189) |
| 复习写入 `review` | 120 | [120–156](https://github.com/2667598938/yanshi/blob/b2959abf7d47d07dc93c8bf9f2879da830404f5b/web/src/stores/mistakes.js#L120-L156) | [120–163](https://github.com/2667598938/yanshi/blob/89aee4c75d0fcfc61aec987359e27d28b3112d67/web/src/stores/mistakes.js#L120-L163) | [124–184](https://github.com/2667598938/yanshi/blob/9a89aa829fca8bf29982ea04f6562b4abd1bd34e/web/src/stores/mistakes.js#L124-L184) |
| 待发记录合并 `upsertOutbox` | 66 | [66–91](https://github.com/2667598938/yanshi/blob/b2959abf7d47d07dc93c8bf9f2879da830404f5b/web/src/sync/engine.js#L66-L91) | [66–96](https://github.com/2667598938/yanshi/blob/89aee4c75d0fcfc61aec987359e27d28b3112d67/web/src/sync/engine.js#L66-L96) | [66–97](https://github.com/2667598938/yanshi/blob/9a89aa829fca8bf29982ea04f6562b4abd1bd34e/web/src/sync/engine.js#L66-L97) |
| 待发批次落库 `pushOutbox` | 232 | [232–254](https://github.com/2667598938/yanshi/blob/b2959abf7d47d07dc93c8bf9f2879da830404f5b/web/src/sync/engine.js#L232-L254) | [246–276](https://github.com/2667598938/yanshi/blob/89aee4c75d0fcfc61aec987359e27d28b3112d67/web/src/sync/engine.js#L246-L276) | [247–277](https://github.com/2667598938/yanshi/blob/9a89aa829fca8bf29982ea04f6562b4abd1bd34e/web/src/sync/engine.js#L247-L277) |
| 采纳本机或云端 `resolveConflict` | 177 | [180–212](https://github.com/2667598938/yanshi/blob/b2959abf7d47d07dc93c8bf9f2879da830404f5b/web/src/sync/engine.js#L180-L212) | [188–226](https://github.com/2667598938/yanshi/blob/89aee4c75d0fcfc61aec987359e27d28b3112d67/web/src/sync/engine.js#L188-L226) | [189–227](https://github.com/2667598938/yanshi/blob/9a89aa829fca8bf29982ea04f6562b4abd1bd34e/web/src/sync/engine.js#L189-L227) |

## 服务端冲突和恢复

出现 `40902` 时，先对照提交时的 `expectedRevision` 和服务端返回版本，再查本机选择如何入队。恢复备份后，另看游标超前时是否退回全量快照。

| 读写位置 | 原引用行 | 旧基线 | 主线 | #236 |
| --- | ---: | --- | --- | --- |
| 拉取与提交路由 | 15 | [15–49](https://github.com/2667598938/yanshi/blob/b2959abf7d47d07dc93c8bf9f2879da830404f5b/server/app/routers/sync.py#L15-L49) | [18–52](https://github.com/2667598938/yanshi/blob/89aee4c75d0fcfc61aec987359e27d28b3112d67/server/app/routers/sync.py#L18-L52) | 同主线 |
| 增量拉取 `pull_records` | 89 | [107–157](https://github.com/2667598938/yanshi/blob/b2959abf7d47d07dc93c8bf9f2879da830404f5b/server/app/services/sync.py#L107-L157) | [102–152](https://github.com/2667598938/yanshi/blob/89aee4c75d0fcfc61aec987359e27d28b3112d67/server/app/services/sync.py#L102-L152) | 同主线 |
| 版本比对、冲突及整条覆盖 | 276 | [276–361](https://github.com/2667598938/yanshi/blob/b2959abf7d47d07dc93c8bf9f2879da830404f5b/server/app/services/sync.py#L276-L361) | [262–351](https://github.com/2667598938/yanshi/blob/89aee4c75d0fcfc61aec987359e27d28b3112d67/server/app/services/sync.py#L262-L351) | 同主线 |
| 增量、删除、重放和恢复后的全量读取 | 6 | [6–29](https://github.com/2667598938/yanshi/blob/b2959abf7d47d07dc93c8bf9f2879da830404f5b/server/app/tests/test_sync_cursor.py#L6-L29) | [6–36](https://github.com/2667598938/yanshi/blob/89aee4c75d0fcfc61aec987359e27d28b3112d67/server/app/tests/test_sync_cursor.py#L6-L36) | 同主线 |
| 双设备冲突返回服务端版本 | 60 | [60–84](https://github.com/2667598938/yanshi/blob/b2959abf7d47d07dc93c8bf9f2879da830404f5b/server/app/tests/test_sync_conflict.py#L60-L84) | [115–154](https://github.com/2667598938/yanshi/blob/89aee4c75d0fcfc61aec987359e27d28b3112d67/server/app/tests/test_sync_conflict.py#L115-L154) | 同主线 |

## 数据表和迁移

原预检将 `68fa3d9f4664` 记为当时的迁移头。现有组合另查[三分支迁移检查](../development/recovery-2026-12-12.md#一次检查多条迁移线)。类型回填的原链接指向空行，实际升级逻辑从第 12 行开始。

| 读写位置 | 原引用行 | 旧基线 | 主线 | #236 |
| --- | ---: | --- | --- | --- |
| 记录、操作回执及变更模型 | 16 | [16–46](https://github.com/2667598938/yanshi/blob/b2959abf7d47d07dc93c8bf9f2879da830404f5b/server/app/models/learning.py#L16-L46) | [17–45](https://github.com/2667598938/yanshi/blob/89aee4c75d0fcfc61aec987359e27d28b3112d67/server/app/models/learning.py#L17-L45) | 同主线 |
| 创建记录和回执表 `501872be5499` | 20 | [21–44](https://github.com/2667598938/yanshi/blob/b2959abf7d47d07dc93c8bf9f2879da830404f5b/server/alembic/versions/501872be5499_learning_sync_records_and_operations.py#L21-L44) | [21–44](https://github.com/2667598938/yanshi/blob/89aee4c75d0fcfc61aec987359e27d28b3112d67/server/alembic/versions/501872be5499_learning_sync_records_and_operations.py#L21-L44) | 同主线 |
| 创建变更索引 `e2a4c6d8f0b1` | 11 | [11–17](https://github.com/2667598938/yanshi/blob/b2959abf7d47d07dc93c8bf9f2879da830404f5b/server/alembic/versions/e2a4c6d8f0b1_learning_change_cursor.py#L11-L17) | [11–17](https://github.com/2667598938/yanshi/blob/89aee4c75d0fcfc61aec987359e27d28b3112d67/server/alembic/versions/e2a4c6d8f0b1_learning_change_cursor.py#L11-L17) | 同主线 |
| 回填记录类型 `c2e4f6a8b0d2` | 11 | [12–31](https://github.com/2667598938/yanshi/blob/b2959abf7d47d07dc93c8bf9f2879da830404f5b/server/alembic/versions/c2e4f6a8b0d2_group_change_types.py#L12-L31) | [12–31](https://github.com/2667598938/yanshi/blob/89aee4c75d0fcfc61aec987359e27d28b3112d67/server/alembic/versions/c2e4f6a8b0d2_group_change_types.py#L12-L31) | 同主线 |
| 旧预检时的迁移头 `68fa3d9f4664` | 5 | [5–8](https://github.com/2667598938/yanshi/blob/b2959abf7d47d07dc93c8bf9f2879da830404f5b/server/alembic/versions/68fa3d9f4664_v3_backend_basics.py#L5-L8) | [5–8](https://github.com/2667598938/yanshi/blob/89aee4c75d0fcfc61aec987359e27d28b3112d67/server/alembic/versions/68fa3d9f4664_v3_backend_basics.py#L5-L8) | 同主线 |

## 复测命令

使用两个提交的独立副本和锁定依赖，Node 24.24.0、Python 3.12.16。按[本机开发](../development/local.md)准备环境后，从对应副本的根目录执行。下面的脚本仅按文件是否存在追加 #236 的[旧标签页用例](https://github.com/2667598938/yanshi/blob/9a89aa829fca8bf29982ea04f6562b4abd1bd34e/web/tests/mistake-review-stale-round.test.js#L6)。[入队中断与重开](https://github.com/2667598938/yanshi/blob/9a89aa829fca8bf29982ea04f6562b4abd1bd34e/web/tests/sync.test.js#L117)在第二组。

```bash
cd web
cases=(tests/mistake-edit.test.js tests/mistake-review-due-transition.test.js
       tests/mistake-review-retry.test.js tests/mistake-legacy-outbox-roundtrip.test.js
       tests/sync-boundaries.test.js)
if test -f tests/mistake-review-stale-round.test.js; then
  cases+=(tests/mistake-review-stale-round.test.js)
fi
./node_modules/.bin/vitest run --maxWorkers=3 "${cases[@]}"
./node_modules/.bin/vitest run --maxWorkers=3 tests/mistakes.test.js tests/mistake-delete-retry.test.js tests/review-v3.test.js tests/sync.test.js
cd ../server
python -m pytest -q app/tests/test_sync_cursor.py app/tests/test_sync_conflict.py
```

| 固定版本 | 表单、复习与重放 | 本地写入、重试与同步 | 后端游标与冲突 |
| --- | ---: | ---: | ---: |
| 主线 | 25 通过 | 28 通过 | 9 通过 |
| #236 | 31 通过 | 32 通过 | 9 通过 |

两版所含用例不同，数量差不能换算为已修复的问题数。以上覆盖错题及通用同步。[游客计时和旧记录导入](../development/regression-2026-12-12.md#仍能复现的游客问题)单独验收。
