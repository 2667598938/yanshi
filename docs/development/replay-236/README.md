# 站内身份与 AI 历史回放

[开发顺序](../next.md) · [已有回归](../regression-2026-12-12.md#已有候选修复) · [接入检查](../recovery-2026-12-12.md)

2026-12-13 在 [#236 的 9a89aa82](https://github.com/2667598938/yanshi/commit/9a89aa829fca8bf29982ea04f6562b4abd1bd34e) 隔离复测。[独立审查](https://github.com/2667598938/yanshi/pull/236#pullrequestreview-6313874664)记录了浏览器现象。这里用两个最小用例定位触发条件。原有 9 项相关测试全部通过，新增的 8 个场景中 4 个失败。[单分支 CI](https://github.com/2667598938/yanshi/actions/runs/48983932527) 没有运行下面的额外用例。

## 在临时副本运行

从整理分支根目录用 Bash 执行。需要 Git、Python 3.12、Node.js 和支持 `-addext` 的 OpenSSL。复测使用 Python 3.12.16、Node 24.24.0，复用与候选锁文件一致的已安装依赖。以下给出全新安装方式。不要复制真实账户配置或数据库。

```bash
(
  set -eo pipefail
  ref=9a89aa829fca8bf29982ea04f6562b4abd1bd34e
  git cat-file -e "$ref^{commit}" || git fetch --no-tags origin "$ref"
  work=$(mktemp -d)
  echo "$work"
  git archive "$ref" server web | tar -x -C "$work"
  cp docs/development/replay-236/scan_window.py "$work/server/app/tests/test_scan_window.py"
  cp docs/development/replay-236/navigation-rejection.js "$work/web/tests/navigation-rejection.test.js"
  cd "$work"
  python3.12 -m venv .venv
  .venv/bin/python -m pip install --require-hashes -r server/requirements.lock
  (cd web && npm ci)
  backend=0
  frontend=0
  (cd server && ../.venv/bin/python -m pytest -q -s app/tests/test_scan_window.py app/tests/test_ai_history_coverage.py) || backend=$?
  (cd web && ./node_modules/.bin/vitest run tests/navigation-rejection.test.js tests/auth-restore.test.js) || frontend=$?
  echo "pytest=$backend vitest=$frontend"
  test "$backend" = 0 && test "$frontend" = 0
)
```

原候选两组均返回 1。请核对具体断言，依赖安装失败或测试收集错误不能算复现。修复后替换 `ref` 为实际候选的完整提交号再跑，两组都应返回 0。

## 站内刷新

[前端用例](navigation-rejection.js)以空白页代替起点，使用内存路由、真实设置组件、Pinia 和模拟存储。以用户 7 从 `/me` 进入 `/me/data`，仅模拟本人资料接口错误并隔离无关请求。Vitest 共 6 项通过、1 项失败。

- 429 时身份与缓存均为 7，仍在数据页，符合预期。
- 403 时身份与缓存也均为 7，清除断言失败。[启动流程](https://github.com/2667598938/yanshi/blob/9a89aa829fca8bf29982ea04f6562b4abd1bd34e/web/src/main.js#L79-L95)检查账号是否仍相同，再判断明确拒绝。[设置页挂载](https://github.com/2667598938/yanshi/blob/9a89aa829fca8bf29982ea04f6562b4abd1bd34e/web/src/views/SettingsCategoryView.vue#L483-L488)直接忽略异常。

验收时在真实浏览器补测本人接口明确拒绝后退出、429 恢复、切换账号后旧请求迟到。普通资源无权访问与会话被拒绝要分开判断。这里观察的是本地身份显示，未证明服务端仍允许访问。

## AI 历史扫描

[后端用例](scan_window.py)向临时 SQLite 写入合成历史，每轮两行，先写成功轮再写失败轮。调用实际报价和执行接口，核对本地 TLS 测试服务收到的问答。重复同一幂等键只派发一次，回执相同，免费策略下扣费及钱包预占均为零。pytest 共 7 项通过、3 项失败。

| 成功轮 | 随后失败轮 | 报价及实际带入轮数 | omitted_by | 判定 |
| ---: | ---: | ---: | --- | --- |
| 1 | 31 | 1 | null | 全部带入 |
| 1 | 32 | 0 | null | 漏提示 |
| 0 | 32 | 0 | null | 没有成功历史 |
| 5 | 27 | 4 | turn_limit | 明确提示 |
| 5 | 28 | 4 | null | 漏提示 |
| 5 | 29 | 3 | null | 漏提示 |

[上下文查询](https://github.com/2667598938/yanshi/blob/9a89aa829fca8bf29982ea04f6562b4abd1bd34e/server/app/services/ai_wallet.py#L339-L365)先倒序取 64 行，[完整轮筛选](https://github.com/2667598938/yanshi/blob/9a89aa829fca8bf29982ea04f6562b4abd1bd34e/server/app/services/ai_history_turns.py)看到第 5 个可用轮次才标记轮数限制。28 次失败已占 56 行，剩余 8 行只能看到最近 4 轮。此时有旧轮被省略，带入轮数却与 27 次失败时相同。只测空历史或只数请求条数都会漏掉这个差异。

验收时检查报价、[发送前提示](https://github.com/2667598938/yanshi/blob/9a89aa829fca8bf29982ea04f6562b4abd1bd34e/web/src/views/AiView.vue#L1267-L1284)和实际请求。扫描到边界时区分已知遗漏与无法确认更早记录。若引入新的原因值，前端也须识别。返回编辑应保留草稿且不派发。确认发送应保留当前问题、只带完整成功轮，重试不重复派发或结算。

## 同一候选的其他交接

- [错题升级与游客记录 #197](https://github.com/2667598938/yanshi/issues/197#issuecomment-7654900947)中，候选首次中断后能重试。若在旧主线已经转换日期却未入队，原址升级、重开两次并收到四次同版本云端响应后仍未补传。保留两侧版本，按[代码对照](../../history/learning-sync.md)检查，避免整批覆盖。游客双标签和导入中断另按[游客用例](../regression-2026-12-12.md#仍能复现的游客问题)验收。
- [旧券 #234](https://github.com/2667598938/yanshi/issues/234#issuecomment-7654809634)在 #230、#236 都返回 500。明确减免 20% 的对照券从 19 元减到 15.20 元，取消后返券。保留[旧库升级对照](../regression-2026-12-12.md#仍能复现的旧券问题)。
- [房主转让 #199](https://github.com/2667598938/yanshi/issues/199#issuecomment-7654808986)的 7 项服务与读回测试通过，提议、接受端点和双方界面仍待接入。以上三条来自工单复核，本页两组测试不覆盖这些流程。
