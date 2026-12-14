# 2026-12-14 依赖候选接入对照

[开发导航](../README.md) · [接入顺序](../next.md) · [既有审计基线](../dependency-audit-2026-12-13.md) · [离线清单](inventory.py)

本页固定 2026-12-14 新增的三个 Dependabot PR。它们都是依赖提议，不是业务修复、独立审查或上线验收。三项均从 `main@89aee4c7` 各自生成一个提交，不能把单分支绿色 CI 当成组合候选已验收。

| PR | 固定提交 | 声明变化 | 实际被 CI 安装的版本 | 结论 |
| --- | --- | --- | --- | --- |
| [#239](https://github.com/2667598938/yanshi/pull/239) | `7bd71cab` | `@fontsource/inter` 5.3.0 → 5.3.1 | 锁文件同步为 5.3.1 | 可独立评审；接入后仍查字体加载、首屏和离线构建 |
| [#240](https://github.com/2667598938/yanshi/pull/240) | `f827ec1a` | `vue-router` 4.6.4 → 5.7.0 | 锁文件同步为 5.7.0 | 主版本升级；绿色单元测试不能代替路由浏览器验收 |
| [#241](https://github.com/2667598938/yanshi/pull/241) | `c71ce2d9` | FastAPI 0.165.1 → 0.167.0、Uvicorn 0.55.0 → 0.56.0、Boto3 1.44.19 → 1.44.23 | 仍由旧 `requirements.lock` 安装 0.165.1、0.55.0、1.44.19 | **当前 CI 没有测试声明的新版本，不应按现状接入** |

## 为什么 #241 的绿色 CI 不代表升级通过

#241 只改 `server/requirements.txt`，未改 `server/requirements.lock`。主工作流后端步骤执行：

```sh
pip install --require-hashes -r requirements.lock
python -m pip_audit -r requirements.lock --progress-spinner off
```

API 容器同样从 `requirements.lock` 安装。因此 [#241 的四项 CI](https://github.com/2667598938/yanshi/actions/runs/49268521959)中后端 571 项、容器迁移和恢复验收实际使用旧版三项依赖；`No known vulnerabilities found` 也只描述旧锁。接入前须在干净 Python 3.12 环境重新解析并生成带哈希的锁文件，再运行 `pip check`、`pip-audit`、571 项后端回归、迁移检查及容器验收。锁文件和声明未同步前，不手工编辑 Dependabot 分支，也不把结果记成依赖升级验收。

## #240 的主版本边界

[#240 的四项 CI](https://github.com/2667598938/yanshi/actions/runs/49268507445)通过前端 778 项、后端 571 项和容器验收，前后端各跳过 1 项。前端审计仍为基线中的 5 项中等风险。PR 自带发布说明标记 breaking changes；接入时至少用真实构建复验：

- 未登录入口、登录回跳、游客任务和管理员守卫；
- 直接打开深链接、刷新、前进后退及滚动恢复；
- 查询参数为空、缺失和重复时的解析与默认值；
- 离线页、动态导入失败及会话过期后的重定向。

#240 与 #237、#238 都只在 `web/package-lock.json` 产生一条 Git 冲突；它们的 `package.json` 可以自动合并。先决定是否接入 #237/#238，再从最终声明重新生成一份锁文件，不在冲突块中二选一。

## 接入顺序与组合关系

[#239 的四项 CI](https://github.com/2667598938/yanshi/actions/runs/49268483621)同样通过前端 778 项、后端 571 项和容器验收。三个新 PR 彼此试合无 Git 冲突；它们与 #235、#236 也无冲突。#239 与 #237/#238 无冲突，#241 与 #237/#238 无冲突。

建议顺序：

1. 业务候选和迁移候选先按现有顺序决定；三个依赖 PR 不修复 #234、#197 或 #230/#231/#236 的业务与迁移问题。
2. #239 可作为独立小步；接入后重新跑前端审计及字体、离线产物检查。
3. #240 放在 #237/#238 取舍之后，统一重建前端锁并补浏览器路由验收。
4. #241 等待正式锁文件更新；随后在同一提交上重跑后端、依赖审计、迁移和容器验收。

#230 自身仍有既有的分支差异和测试阻断。三个新 PR 的改动路径均不在 #230 的实际差异中，不能用与 #230 的整分支试合数量评价依赖升级；应先从新主线提取 #230 的业务切片，再在最终候选更新依赖。

## 复测命令

先获取三个固定 PR 头，再运行离线清单：

```sh
git fetch origin \
  refs/pull/239/head:refs/remotes/pr/239 \
  refs/pull/240/head:refs/remotes/pr/240 \
  refs/pull/241/head:refs/remotes/pr/241
python docs/development/replay-dependencies-2026-12-14/inventory.py
```

脚本核对固定父提交、改动路径、声明/锁版本、CI 实际安装入口及组合冲突集合。预期退出 0；若任一 PR 前进、锁文件补齐或工作流改用新声明，应刷新结论，而不是把旧结果套到新提交。
