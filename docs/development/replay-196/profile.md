# 引导日期与梦校的接入核对

[开发导航](../README.md) · [#196](https://github.com/2667598938/yanshi/issues/196) · [同一工单的手工录分](README.md) · [回放脚本](profile.sh)

**先找回 #151 和 #157 的专项测试，再分开处理页面和数据。** [#172](https://github.com/2667598938/yanshi/pull/172) 的说明提到两个子 PR，但[实际合并结果](https://github.com/2667598938/yanshi/commit/4266e13f07094095e95f55a3fcb6c2b8f65ae507)没有带入下列行为。2026-12-13 对照 Git 对象并在临时副本复测。以下两组都需要在最终集成版本重新验收。

## 从哪份改动接手

| 子 PR 与目标 | 有效差异 | #172 合并结果 |
| --- | --- | --- |
| [#151](https://github.com/2667598938/yanshi/pull/151) → [#150](https://github.com/2667598938/yanshi/pull/150) 的分支 | [引导页](https://github.com/2667598938/yanshi/blob/f49fceea4462de5c6de270a5c29db95bc4cc07cd/web/src/views/OnboardingView.vue)与[原测试](https://github.com/2667598938/yanshi/blob/f49fceea4462de5c6de270a5c29db95bc4cc07cd/web/tests/onboarding-view.test.js)支持日期、梦校分别略过 | 两文件均与 #151 的父提交 `5e26c5b2` 相同。保留了整段跳过和使用指引，未保留逐项略过 |
| [#157](https://github.com/2667598938/yanshi/pull/157) → [#153](https://github.com/2667598938/yanshi/pull/153) 的分支 | [名片](https://github.com/2667598938/yanshi/blob/7192cedb682587079ab9f6fa95d113dfcd50b8df/web/src/components/ProfileCard.vue)、[设置](https://github.com/2667598938/yanshi/blob/7192cedb682587079ab9f6fa95d113dfcd50b8df/web/src/views/SettingsCategoryView.vue)与[原测试](https://github.com/2667598938/yanshi/blob/7192cedb682587079ab9f6fa95d113dfcd50b8df/web/tests/profile-daily-goal.test.js)按当前账号读取梦校 | 名片与测试均与 #157 的父提交 `da44937a` 相同。设置页相对该父提交只改了引导入口注释 |

#150 与 #151 的尖端文件树相同，#153 与 #157 也相同。每组取一次差异，保留现有页面布局和账号切换保护。若需核查来源，准备两个父提交后运行以下命令。前两条无差异，最后一条只显示注释。

```bash
merged=4266e13f07094095e95f55a3fcb6c2b8f65ae507
git diff 5e26c5b2fac18a6228ba6047bc1460cd3172ee34 "$merged" -- web/src/views/OnboardingView.vue web/tests/onboarding-view.test.js
git diff da44937afd630dc0737f2c944b7ba57facf19b37 "$merged" -- web/src/components/ProfileCard.vue web/tests/profile-daily-goal.test.js
git diff da44937afd630dc0737f2c944b7ba57facf19b37 "$merged" -- web/src/views/SettingsCategoryView.vue
```

## 考试日期取决于首次读节点的时点

七版均使用各自的注册夹具创建合成账号，确认个人日期为空。先通过同步接口新增一个“模拟考”，再交换读取时间节点和同步个人日期的顺序。两组最终从 `/api/v1/auth/me` 读到的个人日期都是 **2028-12-23**。示例日期只用于测试。

| 操作顺序 | 初试节点 | 出分节点 | 首页时间节点组件 |
| --- | --- | --- | --- |
| 先读节点，再同步档案 | 2027-12-25 | 2028-02-20 | 个人日期已变，组件仍列出旧初试和旧出分日期 |
| 先同步档案，再读节点 | 2028-12-23 | 2029-02-20 | 初试与主日期一致，组件过滤重复项，保留出分日期 |

- [接口用例](dates.py)验证两组自建节点的日期、寄语和版本均未改变。[组件用例](home-dates.js)读取接口导出的合成记录，将个人日期传给真实 [TimeNodesHome](../../../web/src/components/TimeNodesHome.vue#L12-L24)。在主线临时副本中把两组输入都换成档案优先的结果，节点优先断言失败，另一个通过。#236 和第十段的组件在折叠内容中，本轮没有验证首屏可见性。
- [首次查询](../../../server/app/routers/time_nodes.py#L16-L54)在个人日期为空时使用站点默认值并写入记录。以后读取不会重新初始化。[登录后加载](../../../web/src/sync/account.js#L73-L77)会读取节点，因此即使找回 #151 的空白输入和略过按钮，也要验收已有节点。按[日期未知规则](../../specification-baseline/spec/15-r0-02-onboarding.md#L36)区分未知、估算和用户设定，保留用户修改、删除和自建记录，不能只凭日期等于默认值就批量覆盖。

[旧库升级与真实首页复验](https://github.com/2667598938/yanshi/issues/196#issuecomment-7668534396)从 #172 升到主线、#230、#236 和第十段，在 390×844 视口均确认，同日自建的“初试”及寄语在设置个人日期后从列表消失，“模拟考”仍可见，接口仍返回两条。原修改、软删和版本保留。验收需同时比对首页和接口，单独确认同名自建节点的显示规则。

## 梦校要区分设备旧值与目录暂缺

[补充用例](school-state.js)在 #157 的测试夹具中挂载名片和设置页。下表后列指 #172 合并结果、主线、#230、#236 和第十段，均得到同样观察。

| 场景 | #157 | 其余五版 |
| --- | --- | --- |
| 本人未选校，向设备状态注入旧值 pku | 名片提示选择，设置显示尚未选择 | 名片显示北京大学，设置显示北大 |
| 强制重载本人空档案 | 名片和设置仍提示未选 | 设备值清空，名片提示选择，设置值为空白 |
| 本人已选自建学校，目录暂缺 | 名片提示选择，设置显示梦校资料暂不可用 | 名片提示选择，设置值为空白 |
| 恢复目录，改选乙校，重新挂载并读取本机档案 | 正确显示乙校 | 正确显示乙校 |

[名片](../../../web/src/components/ProfileCard.vue#L22-L32)和[设置页](../../../web/src/views/SettingsCategoryView.vue#L219-L231)在本人未选时会回退到设备值，[档案加载](../../../web/src/stores/profile.js#L22-L49)可清掉它。测试刻意注入了旧值，不能据此断言正常换号一定会串显。目录暂缺时原学校标识仍在，未发生自动写回。接入后另验真实换号、冷启动、断网重试和跨设备同步，名片、设置和选择器应能区分未选择与资料暂不可用。

## 运行与判读

在整理分支根目录用 Bash 运行。准备[脚本](profile.sh)中的七个完整提交，缺对象时按需执行 `git fetch --no-tags origin <完整提交号>`。脚本只读 Git 历史，在新临时目录中使用合成 SQLite、FastAPI TestClient、Vue 和模拟本机数据库。前端测试禁用真实 fetch。实测复用与主线锁匹配的 Python 3.12.16 和 Node 24.24.0 环境。前三个历史版本的锁与主线不同，本轮未按各自旧锁安装。

```bash
(
  set -eo pipefail
  deps=$(mktemp -d)
  git archive 89aee4c75d0fcfc61aec987359e27d28b3112d67 \
    server/requirements.lock web/package.json web/package-lock.json | tar -x -C "$deps"
  python3.12 -m venv "$deps/venv"
  "$deps/venv/bin/python" -m pip install --require-hashes -r "$deps/server/requirements.lock"
  (cd "$deps/web" && npm ci)
  bash docs/development/replay-196/profile.sh "$deps/venv/bin/python" "$deps/web/node_modules"
)
```

- 每版后端 6 项通过，包括 2 项读写顺序快照。#151 单测引导与时间节点，前端 6/6。#157 单测梦校与时间节点，前端 10/10。
- #172 合并结果、[主线](https://github.com/2667598938/yanshi/commit/89aee4c75d0fcfc61aec987359e27d28b3112d67)、[#230](https://github.com/2667598938/yanshi/commit/82329decb6ee7ae238042fa256ab4f87926cc8eb)、[#236](https://github.com/2667598938/yanshi/commit/9a89aa829fca8bf29982ea04f6562b4abd1bd34e)和[第十段](https://github.com/2667598938/yanshi/commit/0fb4da41a97b8a457e907e0101f81b5b0265f262)各 12/14。两项原测试分别停在日期被预填和名片显示北大。补充快照通过表示复现了上述现象。
- 脚本退出 0 包含五次预期的 Vitest 退出 1，检查失败用例及关键文本。首行 `Evidence` 指向临时目录，按短 SHA 查看 `views.json` 及 `server/*-first.json`。正式修复需在新候选上以产品预期重验，独立审查另记。
