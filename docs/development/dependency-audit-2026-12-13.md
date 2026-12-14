# 依赖审计对照 · 2026-12-13

[开发导航](README.md) · [接入顺序](next.md) · [CI 配置](../../.github/workflows/ci.yml) · [离线检查器](../../tools/check_dependency_audit.py)

> 2026-12-14 新增的 #239–#241 见[三项依赖候选接入对照](replay-dependencies-2026-12-14/README.md)。其中 #241 只改直接声明，CI 与容器仍安装旧锁，绿色结果没有覆盖所提议的新后端版本；#240 是路由器主版本升级并与 #237/#238 的前端锁冲突。

**前端 CI 通过时仍有 5 项中等风险。** 下表五次前端审计都使用 Node 22.23.5、npm 10.9.9 和 `--audit-level=high`。本次核对发现，五份报告的严重程度、涉及路径和公告编号一致。后端五次 `pip-audit` 均输出 `No known vulnerabilities found`。#230 随后的 [pytest 日志测试失败](integration-2026-12-12.md#230-日志测试顺序)，后端作业整体未通过。

## 从作业找到对应代码

以检出步骤的 `Merge ... into ...` 为准。PR 分支头、当时的目标提交与 CI 实际运行的临时合并提交分别记录。点击前端作业后搜索 `# npm audit report`，安装步骤也会打印一次数量。

| PR | 分支头 | 当时的 main | CI 检出 | 作业日志 |
| --- | --- | --- | --- | --- |
| #235 第三批 | `1e8fb07` | `89aee4c` | `991f6b9` | [前端](https://github.com/2667598938/yanshi/actions/runs/48986590093/job/150671457823) · [后端](https://github.com/2667598938/yanshi/actions/runs/48986590093/job/150671457544) |
| #235 第十二批 | `19a9220` | `89aee4c` | `51ac018` | [前端](https://github.com/2667598938/yanshi/actions/runs/49038357844/job/150838512663) · [后端](https://github.com/2667598938/yanshi/actions/runs/49038357844/job/150838512785) |
| #230 | `82329de` | `c206e21` | `ab3222b` | [前端](https://github.com/2667598938/yanshi/actions/runs/48463602697/job/148869880516) · [后端](https://github.com/2667598938/yanshi/actions/runs/48463602697/job/148869880498) |
| #231 | `e213def` | `89aee4c` | `2712305` | [前端](https://github.com/2667598938/yanshi/actions/runs/48561493992/job/149204924043) · [后端](https://github.com/2667598938/yanshi/actions/runs/48561493992/job/149204924192) |
| #236 | `9a89aa8` | `89aee4c` | `c6247ed` | [前端](https://github.com/2667598938/yanshi/actions/runs/48983932527/job/150662934994) · [后端](https://github.com/2667598938/yanshi/actions/runs/48983932527/job/150662934997) |

在 [#235 第十二批](https://github.com/2667598938/yanshi/commit/19a9220f487469a58f6261a3f5f206cd25b96dcf) 固定三个 Git 文件对象。表中五个分支头、`main@89aee4c` 以及[前五段](review-2026-12-13.md)、[第六至八段](review-followup-2026-12-13.md)、[第九、十段](review-guest-mobile-2026-12-13.md)的十个审阅提交均与下表一致。审阅提交只核对文件，未据此推定其审计作业结果。

| 文件 | Git blob |
| --- | --- |
| [前端声明](../../web/package.json) | `4b4793d47c229f66355643b626764ddc32eb817b` |
| [前端锁](../../web/package-lock.json) | `103fa5593ebd014065b8b3d84fd7b9f0dd35e3f3` |
| [后端锁](../../server/requirements.lock) | `a810960794b66e00300a41bbc57b577382ddfbe7` |

可用 #230 的旧目标 `c206e21` 做反例。两份锁都相同，`git diff c206e21 82329de -- web/package.json` 仅显示测试脚本增加两项 Node 测试。文件变化时先看差异，再判断依赖是否变化。

## 五项来自哪里

在对应提交的 `web/` 目录运行下列命令。只读锁文件，无需安装模块。

```sh
npm ls --package-lock-only --all --offline --ignore-scripts @vue/test-utils js-beautify editorconfig glob minimatch
```

入口是 `@vue/test-utils@2.6.0`，经 `js-beautify@2.0.3` 分到两路。一路经过 `glob@13.0.7`，另一路经过 `editorconfig@3.0.2`，两路共用 `minimatch@10.2.6`。五个包的锁条目均为 `dev: true`。报告列出五条安装路径，直接关联公告的是以下两个包。

| 包 | 报告中的公告编号 |
| --- | --- |
| glob | `GHSA-qxr8-q827-836c`、`GHSA-c6wh-w8c3-cv3g` |
| minimatch | `GHSA-g3hv-75wg-m249`、`GHSA-c859-jr93-m5j4` |

开发依赖仍会参与测试和构建。日志建议的强制修复会安装 `@vue/test-utils@2.4.11`，低于声明范围 `^2.5.1`。本次未执行该建议。升级或回退应单独评审，核对测试兼容性、构建结果和实际发布内容。

## 比较新候选

在根目录使用已获取的提交。先核对输入，必要时从有权限的环境另取日志。下面最后两行需 GitHub CLI 和仍可下载的作业日志。

```sh
python tools/check_dependency_audit.py origin/main 82329de e213def 9a89aa8 1e8fb07 19a9220
python tools/check_dependency_audit.py c206e21
gh run view 49038357844 --repo 2667598938/yanshi --job 150838512663 --log > /tmp/yanshi-150838512663.log
python tools/check_dependency_audit.py 19a9220 --log /tmp/yanshi-150838512663.log
```

第二条预期返回 1，其余预期为 0。比较下一次作业时替换提交、运行 ID、前端作业 ID 和日志文件名。每个 `--log` 单独对照固定报告，可重复传入。检查器本身离线运行，默认只读 `HEAD`，忽略未提交改动。日志和提交的对应关系需按检出步骤人工确认。后端结果单独查后端作业。

| 退出码 | 含义与处理 |
| --- | --- |
| 0 | 指定文件对象一致。若提供日志，审计命令、汇总、严重程度、安装路径和包对应的公告也一致，仍有上述风险。 |
| 1 | 有差异，逐项复核。报告清零、阈值改变、数量相同但公告替换也会触发。 |
| 2 | 输入不可用，例如缺少提交、仅有安装摘要、重复审计步骤或缺失报告汇总。核对日志完整性和 npm 输出格式。 |

## 收藏墙的依赖变化

[#237 的 2dfcaeeb](https://github.com/2667598938/yanshi/commit/2dfcaeeb2c4a0088af73768137f3fa67e95dbdd4) 新增运行依赖 `matter-js@0.20.0`。前端声明和锁文件对象分别变为 `e43282e4` 和 `31b0cc81`，后端锁未变。[前端作业](https://github.com/2667598938/yanshi/actions/runs/49114655087/job/151082076359)检出合成提交 `b0876ee`（目标 `89aee4c7`），Node 22.23.5、npm 10.9.9，Vitest 788 项通过，1 项跳过。PR 说明另记启用浏览器后的自测，分别保留。

沿用上节命令，替换为运行 `49114655087`、作业 `151082076359` 和提交 `2dfcaeeb`。检查器预期退出 1，输入文件有变化，报告仍为相同路径和公告的 5 项中等风险。接入时按新锁文件准备依赖，勿复用主线的安装目录。参见[试合和计时复验](verify-inventory.md#成就收藏墙增量)。

上述运行的后端作业随后取消。[第二个提交 caa509e9](https://github.com/2667598938/yanshi/commit/caa509e921e071d6bf28f5706c5544162b1552a2) 的[四项 CI](https://github.com/2667598938/yanshi/actions/runs/49115378870)均通过。[新前端作业](https://github.com/2667598938/yanshi/actions/runs/49115378870/job/151084431734)检出 `10d86f8`，Vitest 788 项通过、1 项跳过。相对首个提交，声明、锁文件及审计报告未变。与主线基线对照仍应退出 1。

## #238 沿用收藏墙锁文件

[#238 的 24f1703](https://github.com/2667598938/yanshi/commit/24f1703ba29d62fe10ea28a309749f61959ada3e) 是 `caa509e9` 的后代，后续两个布局提交未再修改前端声明、前端锁或后端锁。[四项 CI](https://github.com/2667598938/yanshi/actions/runs/49121186100)均通过；[前端作业](https://github.com/2667598938/yanshi/actions/runs/49121186100/job/151102635926)检出 `59dc175`，Vitest 803 项通过、1 项跳过，仍报告相同 5 项中等风险。

用 `python tools/check_dependency_audit.py 24f1703 --log <该前端日志>` 对照时，因相对主线新增 `matter-js`，固定输入比较预期退出 1；日志部分仍应显示审计报告未增加。先按[#238 的堆叠边界](replay-238/README.md)决定是否整体采用收藏墙和布局，再准备对应锁文件，不要将布局提交错误归因为再次更换依赖。

## 发布候选重新审计

公告会更新。对拟发布的同一提交，在干净隔离环境按当时的工作流重跑。前端在 `web/` 执行 `npm ci`、`npm test`、`npm audit --audit-level=high --registry=https://registry.npmjs.org` 与 `npm run build`。后端在 `server/` 使用独立虚拟环境，按工作流安装带哈希的锁定依赖及 `pip-audit==2.10.1`，运行 `python -m pip_audit -r requirements.lock --progress-spinner off`。

交接记录应带提交与目标 SHA、实际检出 SHA、作业链接、运行时间、工具版本、锁文件对象、报告变化及处置结论。历史结果不能代替新审计、独立审查、[组合迁移检查](recovery-2026-12-12.md#一次检查多条迁移线)或上线验收。
