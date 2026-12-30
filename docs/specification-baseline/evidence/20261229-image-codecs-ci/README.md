# 图片依赖安全与集成验收

[工单 #343](https://github.com/2667598938/yanshi/issues/343) · [改动 #351](https://github.com/2667598938/yanshi/pull/351) · [集成检查 #352](https://github.com/2667598938/yanshi/pull/352)

## 验收对象

[检查快照](checks.json)核对 GitHub 的 PR 编号、源提交、目标提交、测试合并树和每个作业的结果。逐一核对 9 个作业日志中的检出提交。PostgreSQL 迁移作业直接检出源提交，其他作业检出 GitHub 测试合并提交，两者目录树相同。三份工作流均通过。#351 后续的交接提交单独记录，不继承 #352 的检查结果。

| 对象 | Git 标识 |
| --- | --- |
| 规范 main | `89aee4c75d0fcfc61aec987359e27d28b3112d67` |
| 代码父提交 [#350](https://github.com/2667598938/yanshi/pull/350) | `1a1bfff8196cb64c09085635ac4007afc05b9cca` |
| #352 候选 | `a24381459273f4b0c636585dd8cb3ae989cb96be` |
| 目标 dev | `0cba3b48ce2f21dc10acdb94790eb444354931ce` |
| GitHub 测试合并提交 | `0db9d94697b7755d45647fdb47af5a3d81be6f38` |
| 测试合并树与候选树，已比对一致 | `0051239727592a8cfb0b74ac82d91e5a913b14f9` |

## 安全整改

[前一次检查](../20261229-ci-gate-343/README.md)的后端审计因 Pillow 13.0.0 命中 [CVE-2026-137940](https://github.com/advisories/GHSA-rr9w-vmjp-9cg9) 失败。复核时 PyPI 最新正式版仍为 13.0.0。原生回补只作用于另行安装补丁的环境。此次删除 Pillow、补丁构建及安装路径，保留应用依赖解析、失败退出和报告上传，增加一次按固定版本的直接扫描。未添加漏洞豁免。

- `0a222d17` 固定 pyvips 3.2.0 与 pyvips-binary 8.18.8，重新生成哈希锁。上传和 AI 视觉只使用 JPEG、PNG、WebP 专用解码器，限制单边 4096 像素。保留类型与扩展名校验、方向处理、透明背景填白、移除元数据、长边 2048 和 512 方形头像。重试指纹仍取槽位及原始输入字节。
- `15e61deb` 按项目规则修复格式和静态检查，将 Ruff 与 Prettier 纳入 CI。#350 的 52 个前端文件已统一格式。后端两个文件的格式问题随前两个提交修复，并简化 Alembic 的 FTS 表过滤条件。
- `3ac9ef3e` 将以往另跑的 PostgreSQL 并发和浏览器检查加入 CI。一次性 PostgreSQL 通过 Unix 套接字提供服务，容器关闭外部网络。两个 PostgreSQL 专项报告都必须有实际用例且没有跳过。使用合成账号和模拟上游。
- `a2438145` 补齐审计覆盖。[首轮 CI](https://github.com/2667598938/yanshi/actions/runs/52487600810) 在 `3ac9ef3e` 通过，实际报告只有 84 项。pip 的安装计划未列出构建工具已安装的 `packaging==26.4`。此提交只更改 CI 和复跑说明。应用依赖解析时将 `PIP_IGNORE_INSTALLED=1` 限定在 pip-audit 的临时环境，另用 `--disable-pip --require-hashes` 直接读四份锁文件。两次扫描均开启 `--strict`。哈希安装与依赖兼容性检查仍单独执行。下表仅记录更新后的候选。

已有图片不重写。新 JPEG 的内容字节及计费大小可能不同。更新时使用全新虚拟环境，避免遗留旧包。CI 和 API 镜像安装后均检查 Pillow 残留、原生版本和三种格式的编解码。依赖扫描描述的是已知 Python 软件包漏洞，不能覆盖所有原生库缺陷。回退到原锁文件会重新引入已知告警。

## GitHub Actions

[完整 CI](https://github.com/2667598938/yanshi/actions/runs/52492321538) 的 7 个作业均成功。下表保留默认套件原始计数，与专项用例分开记录。

| 检查 | 结果 |
| --- | --- |
| [后端审计](https://github.com/2667598938/yanshi/actions/runs/52492321538/job/162393292666) | [pip-audit 报告](https://github.com/2667598938/yanshi/actions/runs/52492321538/artifacts/18131398215)中应用 85 项、含 CI 工具共 90 项，包名和版本与四份锁文件逐项一致，0 项跳过，0 个已知漏洞，没有 Pillow |
| [后端测试](https://github.com/2667598938/yanshi/actions/runs/52492321538/job/162393293250) | 哈希安装、编解码、依赖兼容性、迁移升级与结构比对通过。pytest 1,089 项通过，5 项跳过，37 条警告 |
| [前端构建](https://github.com/2667598938/yanshi/actions/runs/52492321538/job/162393293189) | Node 5 项、Vitest 1,204 项通过，管理员浏览器 1 项默认跳过。npm audit 与构建通过 |
| [隔离回归](https://github.com/2667598938/yanshi/actions/runs/52492321538/job/162393293219) | [两份 JUnit 报告](https://github.com/2667598938/yanshi/actions/runs/52492321538/artifacts/18132164313)中，PostgreSQL 17.12 上钱包和配额并发 5 项、房间和同步及错题浏览器 12 项通过，均无跳过。在 Chrome 158 另启管理员浏览器 1 项通过，覆盖 1280 和 390 像素宽度 |
| [静态与格式检查](https://github.com/2667598938/yanshi/actions/runs/52492321538/job/162393293285) | 后端 Ruff 检查和格式、前端 Prettier 通过 |
| [Linux 容器验收](https://github.com/2667598938/yanshi/actions/runs/52492321538/job/162393293042) | 临时容器迁移、认证、重启、重复更新与备份恢复通过。镜像内三种编解码验证通过 |
| [协作检查](https://github.com/2667598938/yanshi/actions/runs/52492321538/job/162393293471) | 任务队列检查和 33 项工具单元测试通过。Codex task status 不计入项目 CI |
| [PostgreSQL 迁移](https://github.com/2667598938/yanshi/actions/runs/52492321482) | 旧成员关系的升级、回退和再升级 1 项通过，0 项跳过 |
| [R1 身份验收](https://github.com/2667598938/yanshi/actions/runs/52492321485) | 73 项通过，0 项跳过。可选代理预览未启用 |

后端测试的警告涉及 OpenTelemetry 日志模块弃用、Alembic 路径分隔符和 Python 3.12 的 SQLite 时间适配器弃用。默认套件的跳过项保留原始计数。需要一次性 PostgreSQL 实例的 5 项和需要真实浏览器的 1 项管理员流程均在隔离回归中执行通过。快照列明两份 PostgreSQL 专项报告的用例名。

下载并核对全部 4 份 GitHub 归档的 SHA-256，结果与公开摘要一致。快照保留作业、报告及到期时间。独立审核尚未完成。核验时 main 和 dev 仍锁定 Pillow 13.0.0，候选通过不会改变这些分支。main 摘要显示已保护，必需检查列表为空。完整保护接口返回 403，未能核实管理员要求。未改保护配置、合并或部署。源或目标提交变化后需重新核对。

## 本地补充验证

本地定向回归覆盖本轮图片处理和业务代码。最后一次代码提交只调整工作流和后端说明。

- Python 3.12 干净环境按哈希安装，`pip check`、编解码自检通过。19 项新增测试和 95 项相关业务回归通过。合并扫描应用、PostgreSQL、Playwright 及 Ruff 四份锁文件共 90 个依赖，0 项跳过、0 个已知漏洞。
- Chromium 156 离线生成 JPEG、PNG 和 WebP，再解码后端输出。普通附件与头像共六组尺寸和颜色检查通过。另验灰阶、半透明与 16 位输入等六组颜色样本，均通过。SQLite 上另跑同步冲突、离线复习和错题图片浏览器测试 7 项通过。
- 在候选提交另启 PostgreSQL 17.12 执行 `--runtime`，88 项房间接口测试通过，0 项跳过，覆盖席位并发、角色授权、设备接管、共享和在线状态。
- 前端 Node 5 项、Vitest 1,204 项通过，默认跳过 1 项管理员浏览器。生产构建通过，保留原有动态导入提示。后端全目录 Ruff、前端 Prettier 和 SQLite 迁移结构比对通过。

[后端说明](../../../../server/README.md)列出隔离环境复跑命令。在包含本页的提交上从仓库根目录核对归档与 PR 状态。最后一行需要 GitHub 只读访问。

```bash
sha256sum -c docs/specification-baseline/evidence/20261229-image-codecs-ci/SHA256SUMS.txt
python3 tools/codex_queue.py
python3 -m unittest discover -s tools -p 'test_codex_*.py'
python3 - <<'PY'
import json, subprocess
from pathlib import Path
from tools.codex_pr_status import ci_summary, required_workflows

data = json.loads(Path('docs/specification-baseline/evidence/20261229-image-codecs-ci/checks.json').read_text())
head, base = data['candidate'], data['base_sha']
assert data['merge_parents'] == [base, head]
jobs = [j for w in data['workflows'] for j in w['jobs']]
assert len(jobs) == 9 and all(j['conclusion'] == 'success' for j in jobs)
assert {j['checked_out_sha'] for j in jobs} == {data['merge_sha'], head}
assert subprocess.check_output(['git', 'rev-parse', head + '^{tree}'], text=True).strip() == data['tree']
pr = {'number': 352, 'head': {'sha': head}, 'base': {'sha': base}}
required = required_workflows('2667598938/yanshi', 352, [])
state, results = ci_summary(pr, data['workflows'], required)
assert set(required) == set(results) and len(required) == 3
assert state == 'success' and results == data['status_snapshot']['workflows']
print(head, state)
PY
python3 tools/codex_pr_status.py 352
```
