# HELP-01 分类可见性和全文搜索

规范 89aee4c75d0fcfc61aec987359e27d28b3112d67，直父 #279 dfaf0cd1b073528a8efffa6b9176e07b5bc1fed6，候选 355f4ee7b7ec542875b8e4cc14e53596fc740942。授权 AUTH-OWNER-SINGLE-20261207。单执行者按整体开发指令接续，未改旧分支 #244。

## 改动与证据

- 原版分类关闭后，普通列表、精选、短词、长词搜索仍各显示一条记录，且反馈 HTTP 200。详情却已禁止访问。现在所有用户入口共用已发布且分类已启用的判定。停用不删除数据，管理员仍能查阅，重新启用恢复访问。
- 构造 301 条草稿与两条公开文章同时命中关键词，原版先截前 300 个 ID 导致搜索为空。改用 [SQLite FTS5 内置 rank](https://www.sqlite.org/fts5.html#sorting_by_auxiliary_function_results)，将命中集与可见文章关联，整条查询末尾再限制 100 条。全文搜索按 BM25 相关度，分数相同时按原精选、排序值和 ID。无关键词不改变顺序。短词与无 FTS 索引路径继续模糊查询。不增加常驻搜索服务或镜像依赖。
- PostgreSQL 17.12 独立迁移库，事务内插入合成分类与文章，验证精选和中文关键词、反馈检索、停用后不可见、管理员可查，事务回滚。跳过 SQLite 专用 MATCH，避免 PostgreSQL 事务中断。未改公开响应字段或用户权限体系。

## 测试

原实现只加入新增测试，两项失败。修正后 server 定向 17 通过、4 警告，web 管理帮助与客服 3 通过，Ruff 与格式通过。各组覆盖不相加。

```bash
cd server
python -m pytest -q --tb=line app/tests/test_help.py -k 'disabled_category or filters_before'
python -m pytest -q --tb=line -n 3 app/tests/test_help*.py app/tests/test_13456_features.py
ruff check app/{services,routers}/help.py app/tests/test_help.py
ruff format --check app/{services,routers}/help.py app/tests/test_help.py
cd ../web
node_modules/.bin/vitest run tests/admin-help-support-ops.test.js
```

#279 任务快照 1964 通过。整项目完整 CI、正式独审与严格依赖审计待核。本批未部署。回退可关闭本草稿保留直父，不回退到会展示已停用分类的对外服务。
