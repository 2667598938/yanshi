# AI 网关合同与长消息复测

[开发顺序](../next.md) · [分支冲突](../integration-2026-12-12.md) · [历史轮次与实际派发](../replay-236/README.md#ai-历史扫描) · [代码入口](../modules.md)

**先对齐目录、页面、报价和运行的长度约定，再接会话分支。** #232 和 #236 都能独立处理长问题，两边上限和读取方式不同。先按[开发顺序](../next.md)核对 #232 的网关与 #236 的历史选取，保留 #231 的[分支入口](https://github.com/2667598938/yanshi/blob/e213deff30a1def3612bed34a6605f02fb3816a1/server/app/routers/ai.py#L999-L1003)。后续提取 #230 的页面改版时再检查一次输入框。

## 先区分两份同名合同

- [首批 API-CONTRACT.md](../../ai-sprint/20261207/API-CONTRACT.md#普通文本隔离钱包)的测试环境、指定模型和生产始终返回 `40920` 是早期限制。[同名接口提案的第八轮](../../ai-sprint/20261207/codex4/API-CONTRACT.md#L466-L528)记录了后续变更。两份原文、[协调记录](../../ai-sprint/20261207/COORDINATION.md)和[合成页面审阅](../../ai-sprint/20261207/GEMINI-VISUAL-AUDIT.md)用于回溯。
- 固定主线的[计量开关](../../../server/app/config.py#L139-L152)默认关闭。已登录用户请求报价和运行时关停返回 HTTP 409、业务码 `40920`，未登录返回 401。开启后仍须检查[授权模型目录](../../../server/app/services/ai_gateway.py#L34-L60)、额度和请求内容。指定模型 ID 可省略，目录优先采用有效的后台默认项。五版都在临时测试中切换环境字段核过开关，未连接生产。
- [报价和运行](../../../server/app/routers/ai_admin.py#L87-L124)分别校验请求。运行多出可选的 `quote_id`，重试需沿用同一请求键。[取消路由](../../../server/app/main.py#L181-L185)在创建应用时按开关注册。验证取消要新建应用，不能只在运行中改配置。下面的并发用例同时检查非本人取消被拒、重复取消、预占释放及晚到结果不扣款。

## 五版对照

2026-12-13，以同一问题分别测试普通汉字「研」和补充平面汉字「𠀀」。表中上限按 Unicode 码点计，仅针对普通文本的 `/api/v1/ai/quotes` 和 `/api/v1/ai/runs`。目录字段为 `/api/v1/ai/catalog` 的 `max_message_chars`。

| 固定版本 | 目录字段 | 后端上限 | 对应页面 |
| --- | --- | ---: | --- |
| [main](https://github.com/2667598938/yanshi/commit/89aee4c75d0fcfc61aec987359e27d28b3112d67)、[#230](https://github.com/2667598938/yanshi/commit/82329decb6ee7ae238042fa256ab4f87926cc8eb)、[#231](https://github.com/2667598938/yanshi/commit/e213deff30a1def3612bed34a6605f02fb3816a1) | 无 | 4,000 | 静态核对[输入框](../../../web/src/views/AiView.vue#L2526)均为 `maxlength="4000"`，浏览器按 UTF-16 码元限制，补充平面字符占两个码元 |
| [#232](https://github.com/2667598938/yanshi/commit/740a93f65554d3aea78f3887fbdc5ba7150bc407) | 32,000 | 32,000 | [读目录](https://github.com/2667598938/yanshi/blob/740a93f65554d3aea78f3887fbdc5ba7150bc407/web/src/views/AiView.vue#L133-L138)，缺字段时回退 4,000 |
| [#236](https://github.com/2667598938/yanshi/commit/9a89aa829fca8bf29982ea04f6562b4abd1bd34e) | 无 | 8,192 | [固定 8,192](https://github.com/2667598938/yanshi/blob/9a89aa829fca8bf29982ea04f6562b4abd1bd34e/web/src/views/AiView.vue#L98-L100)，目录给 32,000 时也不放宽 |

**后端实测。** 每版 5 项通过。两类字符各测 4,000、4,001、8,192、8,193、32,000、32,001，共 60 组。22 组成功，模拟上游收到完整问题，同键重放收据一致、仅派发和扣减一次。38 组超限，报价与直接运行均返回 HTTP 400、业务码 `40001`，没有派发或扣减。所有组结束后预占为零。

**页面实测。** #232 和 #236 各通过 3 项组件测试。分别模拟无字段和 32,000 的目录。上限内的补充平面字符完整送到报价与聊天模拟接口。再加一个汉字时保留草稿，两个接口均未调用。

**由上述结果推断的混版风险。** #236 页面配主线、#230 或 #231 时，4,001 至 8,192 个普通汉字能提交到报价，但服务端会拒绝。#232 页面配 #236 时，目录未声明上限，页面会提前拦下这段区间。集成时确定一个限值，复测带字段和缺字段的目录，再用同一候选的真实页面与本机 API 验证超限草稿、重试、停止和收据。这里未做混版浏览器联调、真实供应商或上线验收。

## 复测命令

从整理分支根目录运行 Bash。先在本地备齐下列提交，按[本机开发](../local.md)激活装有锁定依赖的 Python 3.12 虚拟环境。五版的 `server/requirements.lock` 相同。[额外用例](limits.py)只复制到临时目录，使用目标版本的合成账号、本机 TLS 模拟服务和临时 SQLite。需允许本机回环连接。依赖的弃用警告不计入通过数。

```bash
(
  set -eo pipefail
  py=$(python -c 'import sys; print(sys.executable)')
  tmp=$(mktemp -d)
  trap 'rm -rf "$tmp"' EXIT
  while read -r sha limit catalog; do
    echo "$sha  limit=$limit  catalog=$catalog"
    mkdir "$tmp/$sha"
    git archive "$sha" server | tar -x -C "$tmp/$sha"
    cp docs/development/replay-ai/limits.py "$tmp/$sha/server/app/tests/test_limits.py"
    (
      cd "$tmp/$sha/server"
      env -i HOME="$tmp" PATH="$PATH" EXPECTED_LIMIT="$limit" EXPECTED_CATALOG="$catalog" \
        "$py" -m pytest -q app/tests/test_limits.py \
        app/tests/test_ai_isolated_wallet.py::test_isolated_wallet_follows_its_switch_in_every_environment \
        app/tests/test_ai_isolated_wallet.py::test_wallet_quote_and_run_follow_the_switch_in_every_environment \
        app/tests/test_ai_isolated_wallet.py::test_wallet_concurrent_reservation_and_cancel_blocks_late_charge
    ) </dev/null
  done <<'REFS'
89aee4c75d0fcfc61aec987359e27d28b3112d67 4000 absent
82329decb6ee7ae238042fa256ab4f87926cc8eb 4000 absent
e213deff30a1def3612bed34a6605f02fb3816a1 4000 absent
740a93f65554d3aea78f3887fbdc5ba7150bc407 32000 32000
9a89aa829fca8bf29982ea04f6562b4abd1bd34e 8192 absent
REFS
)
```

页面测试使用 [组件用例片段](composer.js) 和候选原有的长消息回归。以下用 Node.js 22.12 以上和本地 npm 缓存，缓存不全时先按项目流程准备依赖。实测用 Node.js 24.24.0，设定 `WEB_DEPS` 为可信、已安装同平台依赖的 web 目录绝对路径，核对锁文件后复制依赖。过滤器仅选择本次相关用例。

```bash
(
  set -eo pipefail
  tmp=$(mktemp -d)
  trap 'rm -rf "$tmp"' EXIT
  while read -r sha absent declared; do
    echo "$sha"
    mkdir "$tmp/$sha"
    git archive "$sha" web | tar -x -C "$tmp/$sha"
    cat docs/development/replay-ai/composer.js >> "$tmp/$sha/web/tests/ai-view.test.js"
    (
      cd "$tmp/$sha/web"
      if [ -n "$WEB_DEPS" ]; then
        cmp package-lock.json "$WEB_DEPS/package-lock.json"
        cp -R "$WEB_DEPS/node_modules" .
      else
        npm ci --offline --ignore-scripts --no-audit --no-fund
      fi
      LIMIT_ABSENT="$absent" LIMIT_SET="$declared" ./node_modules/.bin/vitest run \
        tests/ai-view.test.js -t '接入复测|按网关公布的字符上限|长问不静默截断'
    ) </dev/null
  done <<'REFS'
740a93f65554d3aea78f3887fbdc5ba7150bc407 4000 32000
9a89aa829fca8bf29982ea04f6562b4abd1bd34e 8192 8192
REFS
)
```

复测新候选时另加一行完整 SHA。后端两列依次为约定上限和目录预期值，前端两列依次为缺字段、声明 32,000 时的页面预期上限。先核对候选保留相应夹具及原回归，避免将用例改名或过滤后少跑误判为通过。
