# 身份专项验收与主应用对照

[开发导航](../README.md) · [#27 独立审计](https://github.com/2667598938/yanshi/issues/27) · [入口准入设计](../../specification-baseline/review-archives/R1-01A-admission/evidence/a5-formal-entry-admission.md) · [审计任务池](../../specification-baseline/management/AUDIT-BACKLOG.json)

**身份验收请写全 `R1-01A-Txx`。** [统一功能清单](../../acceptance-checklist.md)中的同号用例测的是其他功能。2026-12-13 按 [48 项规格](../../specification-baseline/review-archives/R1-01A-admission/contracts/runtime-acceptance.candidate.json)、[隔离运行证据](../../specification-baseline/review-archives/R1-01A-admission/evidence/a5-runtime-crosswalk.json)和[交付矩阵](../../specification-baseline/management/DELIVERY-CROSSWALK.tsv)逐项对齐。规格保留初始 `not_run`，运行证据记载 44 项覆盖、4 项部分覆盖。V-A1 至 V-A5 仍为 `awaiting_evidence`。

| 身份专项与证据位置 | 还缺什么 | 统一清单中的同号用例 |
| --- | --- | --- |
| [R1-01A-T19](../../specification-baseline/review-archives/R1-01A-admission/evidence/a5-runtime-crosswalk.json#L712) 已注册身份的后续引导 | 核对有效登录用途和验证后的引导合同 | [T19 双设备任务同步](../../acceptance-checklist.md#L69) |
| [R1-01A-T23](../../specification-baseline/review-archives/R1-01A-admission/evidence/a5-runtime-crosswalk.json#L837) 注册回执与手动登录 | 专项已有手动登录前零会话证据。还需在同一合成主体上核对权威钱包和赠额规则 | [T23 备份恢复](../../acceptance-checklist.md#L73) |
| [R1-01A-T41](../../specification-baseline/review-archives/R1-01A-admission/evidence/a5-runtime-crosswalk.json#L1212) 设备会话与角色边界 | 获准的独立合成 Owner 环境及受众、拒绝口径 | [T41 邮件任务重试](../../acceptance-checklist.md#L101) |
| [R1-01A-T48](../../specification-baseline/review-archives/R1-01A-admission/evidence/a5-runtime-crosswalk.json#L1383) 日志、事件与费用 | 同主体的账本对照，批准的集成环境、脱敏日志与故障回滚证据 | [T48 帖子版本冲突](../../acceptance-checklist.md#L113) |

## 复查历史测试来源

[核对脚本](evidence.py)只读固定 Git 对象，无需启动服务。若缺提交，先在整理分支根目录按下列 Bash 示例取回。仅取缺少的对象，不切换工作树。

```bash
(
  set -eo pipefail
  main=89aee4c75d0fcfc61aec987359e27d28b3112d67
  matrix=docs/specification-baseline/review-archives/R1-01A-admission/evidence/a5-runtime-crosswalk.json
  git cat-file -e "$main^{commit}" 2>/dev/null || git fetch --no-tags origin "$main"
  git show "$main:$matrix" | python3 -c 'import json,sys
for item in json.load(sys.stdin)["evidence_catalog"].values():
    print(item["source_sha"])' | {
    missing=()
    for sha in 70a64119dbf37a047831b2db5c02a12313c6acc6 $(cat); do
      git cat-file -e "$sha^{commit}" 2>/dev/null || missing+=("$sha")
    done
    if (( ${#missing[@]} )); then git fetch --no-tags origin "${missing[@]}"; fi
  }
  python3 docs/development/replay-27/evidence.py
)
```

- 48 个编号对应 94 条证据引用，来自 17 个提交、30 组提交与文件。77 组去重后的 Python 用例引用均可定位。容量脚本只查文件存在，参数化测试按函数名定位。
- 有 5 个函数定义相对原证据来源发生变化，涉及 T12、T19、T21、T23、T33、T46。T19 和 T33 共用一个函数。按输出的源提交和路径用 `git diff <源提交> 89aee4c75d0fcfc61aec987359e27d28b3112d67 -- <路径>` 查看差异。函数语法树相同也不能证明夹具、参数和环境相同。
- 退出 0 表示历史映射可核对，1 表示资料不一致或无法解析，2 表示 Git 读取失败。本次未重跑历史用例、下载原始 CI 制品或签署独立审计。

## 区分默认构建与两个专项构建

[交付矩阵候选](https://github.com/2667598938/yanshi/commit/70a64119dbf37a047831b2db5c02a12313c6acc6)和 [#145 分支尖端](https://github.com/2667598938/yanshi/commit/99766bb7ece0d89c785ee925b0bb822c4ac7fdb8)是不同提交。两者与下列四版的 `rebuild/r1-01a`、两个 Web 专项目录和 `R1-01A-admission` 目录的 Git 树分别相同。主应用需单独验证。

| 本轮实际构建的版本 | 可对照的运行证据 |
| --- | --- |
| [主线](https://github.com/2667598938/yanshi/commit/89aee4c75d0fcfc61aec987359e27d28b3112d67) | [保持登录回归](https://github.com/2667598938/yanshi/issues/27#issuecomment-7650198097)覆盖主应用。关闭窗口不能单独证明已经注销 |
| [#236](https://github.com/2667598938/yanshi/commit/9a89aa829fca8bf29982ea04f6562b4abd1bd34e) | [独立浏览器回读](https://github.com/2667598938/yanshi/issues/27#issuecomment-7660481543)中两个专项地址返回 HTTP 200，但页面提示找不到。普通注册后已有刷新会话 |
| [第五段](https://github.com/2667598938/yanshi/commit/8589308188324fb6b6bba083d3d15eeec86091f7) | [同一复验](https://github.com/2667598938/yanshi/issues/27#issuecomment-7660481543)中取消注册保持零会话，明确确认后已有会话。不能据此签收专项 T23 |
| [第十段](https://github.com/2667598938/yanshi/commit/0fb4da41a97b8a457e907e0101f81b5b0265f262) | 本轮仅复查静态构建，未将第五段浏览器结论外推至此版 |

在整理分支根目录运行，另三版替换首行完整提交号。仅使用已核对的本地提交。实测 Node 24.24.0，四版锁文件相同，复用了匹配的已安装依赖。下例给出全新安装步骤。

```bash
ref=89aee4c75d0fcfc61aec987359e27d28b3112d67
(
  set -eo pipefail
  work=$(mktemp -d)
  git archive "$ref" web | tar -x -C "$work"
  cd "$work/web"
  npm ci
  npm run build
  for app in identity-a5 identity-session-a5; do
    ./node_modules/.bin/vite build --config "$app/vite.config.js"
  done
  find dist identity-a5/dist identity-session-a5/dist -name '*.html' | sort
  grep 'script type="module"' identity*/dist/index.html
)
```

四版共 12 次构建均成功。[默认构建](../../../web/vite.config.js)的 `dist/` 各含 `index.html`、`motion-studio.html`、`previews/ai-neural.html`。[注册](../../../web/identity-a5/vite.config.js)和[会话](../../../web/identity-session-a5/vite.config.js)各自生成独立的 `dist/index.html`，脚本路径分别以 `/identity-a5/registration/`、`/identity-a5/session/` 开头。两份专项 HTML 在四版间分别逐字节相同。

[专项工作流](../../../.github/workflows/r1-identity.yml#L1-L13)的代理预览需要手动选择，普通 PR 的构建成功不能证明正式入口可用。接入前按[准入设计](../../specification-baseline/review-archives/R1-01A-admission/evidence/a5-formal-entry-admission.md)核定产品 URL、旧账号和会话过渡、业务使用方及回滚路径，在同一候选上核对实际页面和接口。
