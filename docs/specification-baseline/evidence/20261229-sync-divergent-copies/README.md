# 旧版同步队列中的本机版本核对

[草稿 #350](https://github.com/2667598938/yanshi/pull/350) 接续 [#349](https://github.com/2667598938/yanshi/pull/349) 和 [#344](https://github.com/2667598938/yanshi/pull/344)。对应 [API 同步合同](../../spec/09-api-sync.md) 与[任务版本约束](../../spec/23-r0-05-planning.md)。

| 基线 | 提交 |
| --- | --- |
| 规范 main | `89aee4c75d0fcfc61aec987359e27d28b3112d67` |
| #349 的直父 [#348](https://github.com/2667598938/yanshi/pull/348) | `c3a75a53f7ceea5ba142597d7c2edae0fe5fd187` |
| 代码直父 #349 | `034d719e57c87c7ea21c3c9d0b43481eb2a75b68` |
| 本次代码与测试 | `016fcdf9c54ca4f83824e2186522d2a742e34d4b` |

## 复现与处理

旧版首次登录可能为同一编号留下两份不同的任务。服务端在执行前拒绝同一命令内的重复编号，返回 40004。原客户端会反复提交这批内容。两个副本分处第 1 行和第 201 行时，旧客户端也可能先发其中一份。删除本地任务只移除首行，还会让另一份内容重新上传。

- 首组 7 个新场景在直父失败，原有 73 项通过。修复隔离后，继续补测本机内容对应第二份时的编辑、删除、恢复和未发送相同副本上的编辑，又复现 4 个失败。
- 按记录编号索引核对整条本机队列，只有能证明是相同旧副本时才去重。无法确定的编号暂停发送，其他编号可正常推送，拉取时保留本机待核对记录。即使部分记录同步成功，仍有分歧时也不记为整轮成功。
- 旧命令自身包含重复编号时才按新队列重新组批。有效命令按原编号和原文重放，处理响应时再查副本。任务编辑、恢复和删除按当前可见正文找到对应行。
- 在「我的 → 数据与关于」展开任务。只允许选择版本号为零、能核对当前本机正文且没有在途命令或云端冲突的任务。用户确认后，在同一事务内核对会话、各副本和当前任务，再保存选择并生成一次新变更。云端版本不同仍按原冲突流程处理。其他类型和依据不全的版本原样保留，暂不提供手动合并。

## 开发复验

仅用合成账号、临时数据库、本机 Chromium 与模拟网关。未改动服务端写入协议、迁移、工作流和生产配置。

- 接手时 #349 只有代码提交。该提交上运行 `tests/settings-data-owner.test.js` 和 `tests/sync-boundaries.test.js`，10 项账号数据操作和 73 项同步回归全部通过。本次在后续分支补记该检查点，未修改 #349。
- 前端定向 112 项通过，涵盖副本跨批次、命令重放、事务回滚、切换账号、其他窗口修改和过期选择。后端同步 15 项通过，服务端业务代码与直父一致。
- Prettier、Ruff 静态及格式检查覆盖变动文件。生产构建通过，仍有动态导入提示。浏览器测试依赖包报告 FastAPI 遥测弃用警告。
- 固定代码提交后重新运行前端默认测试，5 项 Node 和 1,204 项 Vitest 通过，1 项管理员浏览器检查默认跳过。单独启用该检查后通过，覆盖 1280 和 390 像素宽度。部分模拟 DOM 测试输出本机 3000 端口连接被拒绝的日志，测试进程正常退出。
- SQLite 3 项通过。隔离 PostgreSQL 17.12 在迁移至最新版本后运行同一组浏览器检查。首次复跑有 1 项在启动阶段超时，另 2 项通过。相同副本用例等待“初始化检查”按钮 15 秒时页面仍显示“正在准备学习空间”，尚未写入副本。保留原超时和断言，重新创建隔离库后 3 项通过。两次命令均仅选择同步检查，未运行其余 5 项房间用例。
- Chromium 使用 390 × 844 视口演练副本选择。服务器先拒绝旧命令，离线写入两份旧任务与一项正常任务，关闭标签再打开。验证这批记录中只有正常任务到达服务器，取消选择不丢失内容。重新确认第二份后，服务器仅新增该版本，版本号为 1。另两项检查覆盖相同副本自动去重和双窗口云端冲突。
- 前端依赖审计未发现已知漏洞。后端按 CI 原命令审计 83 个锁定依赖，0 个跳过，退出 1。Pillow 13.0.0 仍命中 [CVE-2026-137940](https://github.com/advisories/GHSA-rr9w-vmjp-9cg9)，PyPI 和本次审计均未列出修复版本。报告 SHA-256 为 `3ea41c63afdec360cd8e1d1904fb4ced21d88227dd3bb93d1f7b5685e9d90e12`。未变更依赖、已有的临时回补或检查规则。

## 复验命令

从仓库根目录运行。环境为 Node 24.22.3、Python 3.12.14、Chromium 156 和 Docker。后端虚拟环境使用 `pip install --require-hashes -r requirements.lock -r requirements-postgresql-ci.lock`，另装 Playwright 1.66.1 和 Ruff 0.17.8。依赖完整性检查 `python -m pip check` 通过。以下浏览器测试不调用真实模型、支付或生产服务。

```bash
export COMMERCE_ONLINE_ENABLED=false LITELLM_LOCAL_MODEL_COST_MAP=True
export MISTAKE_CHROMIUM=/usr/bin/chromium ROOM_CHROMIUM=/usr/bin/chromium
unset YANSHI_TEST_ROOM_SOCKET
(
  cd web
  npm ci --no-audit --no-fund
  node_modules/.bin/prettier --check src/sync/engine.js src/components/LocalTaskCopies.vue src/views/SettingsCategoryView.vue tests/settings-data-owner.test.js tests/sync-boundaries.test.js
  node_modules/.bin/vitest run tests/sync-boundaries.test.js tests/settings-data-owner.test.js tests/settings-onboarding-entry.test.js --maxWorkers=2 --testTimeout=30000 --hookTimeout=30000
  npm run build
  npm test -- --maxWorkers=3 --testTimeout=30000 --hookTimeout=30000 --reporter=verbose
  npm audit --audit-level=high --registry=https://registry.npmjs.org
  AI_ADMIN_BROWSER=1 AI_ADMIN_CHROMIUM=/usr/bin/chromium AI_ADMIN_PYTHON="$PWD/../server/.venv/bin/python" node_modules/.bin/vitest run tests/ai-admin-browser.test.js --maxWorkers=1
)
export PATH="$PWD/server/.venv/bin:$PATH"
(
  cd server
  ruff check app/tests/sync_conflict_browser_check.py
  ruff format --check app/tests/sync_conflict_browser_check.py
  python -m pytest -q app/tests/test_sync.py app/tests/test_sync_conflict.py --tb=short
  python -m pytest -q app/tests/sync_conflict_browser_check.py -vv --tb=short
)
bash server/scripts/check_postgres_room_migration.sh --browser app/tests/sync_conflict_browser_check.py -k sync_conflict_browser_check -vv --tb=short
python3 tools/codex_queue.py
python3 -m unittest discover -s tools -p 'test_codex_*.py'
sha256sum -c docs/specification-baseline/evidence/20261229-sync-divergent-copies/SHA256SUMS.txt
```

后端安全检查在另一个装有 `pip-audit==2.10.1` 的 Python 3.12 隔离环境中，从 server 目录运行 `python -m pip_audit -r requirements.lock --progress-spinner off --format json -o "$REPORT"`，其中 `REPORT` 指向仓库外的临时文件。数据库结构和依赖清单与 #349 一致。

补记 #349 时，台账检查发现报告缺少 #348 的完整父提交。补录后 33 项协作工具测试全部通过，队列检查通过。

## 合并门禁

[集成草稿 #345](https://github.com/2667598938/yanshi/pull/345) 的固定候选仍为 `b3238847d90843cd7102cd50ba6642932e106cc2`，[原 CI 失败](https://github.com/2667598938/yanshi/actions/runs/52477167245) 继续由 [#343](https://github.com/2667598938/yanshi/issues/343) 跟踪。#350 的目标分支为 `integration/settings-data-owner-dec29`，检查时没有该候选的全量 CI 和独立审批。以上为开发自测，不能代签门禁。本次无合并或部署。
