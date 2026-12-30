# 自定义错因并发与离线首次进入复验

直父 7b5b2300befc1d818b0aa1d947636b52ceece7a9，代码 33907d5bcb4d2d09a4d369cc90cc867d137c8662。

使用合成账号、私有测试库与浏览器本机站点。先安装仓库锁定依赖，在 web 构建。浏览器检查使用已迁移到当前版本的 PostgreSQL 17.12 测试模板和 YANSHI_TEST_ROOM_SOCKET。未设置该变量时运行临时 SQLite。

```bash
(cd web && npm run build && node_modules/.bin/vitest run tests/{mistake*,*navigation*,route*,offline*,p2-*,sync*,clock*,attachments,backup,restore}.test.js --maxWorkers=2 --testTimeout=30000)
cd server
export COMMERCE_ONLINE_ENABLED=false LITELLM_LOCAL_MODEL_COST_MAP=True MISTAKE_CHROMIUM=/usr/bin/chromium
env -u YANSHI_TEST_ROOM_SOCKET python -m pytest -q app/tests/test_mistake_reasons.py app/tests/test_account_ai.py::test_error_type_crud --tb=short
python -m pytest -q app/tests/mistake_reasons_browser_check.py app/tests/test_mistake_reasons.py app/tests/test_account_ai.py::test_error_type_crud --tb=short
```

- 直父复现 4 项前端失败，分别是新增回执逆序、列表迟于删除、改名与新增交错、删除与新增交错。直父 PostgreSQL 在已有 29 项时同时新增两项，两个请求均返回 200。修复后只接受一项，列表保持 30 项。
- 前端构建、23 文件 164 项、Prettier、Ruff 通过。存储不足测试定向让草稿写失败，避免被错因缓存先消耗故障注入。SQLite 接口 3 项与 PostgreSQL 接口及浏览器共 4 项通过。
- Chromium 同账号两管理页及一个错题本页，截留首个成功回执直到第二项可见。两个窗口一致后断网，第一次进编辑页直接选择并保存，重连后交错改名、删除及新增。再断网核对最新选项，回网对照接口，旧题仍保留原标签。浏览器禁用服务工作线程，编辑页和列表页共用懒加载入口。
- 范围为开发自测。未执行跨物理设备的同时编辑、真机系统断网、独立审计或生产验收。
