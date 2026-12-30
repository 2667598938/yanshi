# 固定集成候选与合并检查结果

[草稿 #346](https://github.com/2667598938/yanshi/pull/346) 接续 [#345](https://github.com/2667598938/yanshi/pull/345)。规范 main 为 `89aee4c75d0fcfc61aec987359e27d28b3112d67`，代码直父为 `b3238847d90843cd7102cd50ba6642932e106cc2`，修复提交为 `6ba4a9b91f0900b63f91c1f97f674c5e1d4bbb65`。

## 验收对象

[工单 #343](https://github.com/2667598938/yanshi/issues/343) 的验收对象是 [集成草稿 #345](https://github.com/2667598938/yanshi/pull/345)。本页所在分支只调整状态读取工具并登记证据，不能继承候选的检查结果。未更改工作流、分支保护、正式发布配置或合并状态。

| 核对项 | Git 对象 |
| --- | --- |
| [#344](https://github.com/2667598938/yanshi/pull/344) 与 #345 共用的候选 | `b3238847d90843cd7102cd50ba6642932e106cc2` |
| 集成目标 dev | `0cba3b48ce2f21dc10acdb94790eb444354931ce` |
| GitHub 测试合并提交 | `3408edfd577366a94f462350a47d63477d10f15d` |
| 测试合并树与候选树，已比对一致 | `fe2aea86db2105fd34318bc53b767c40fce2f6a9` |

## GitHub Actions

[检查快照](checks.json) 保留源提交、目标提交、工作流编号、作业、步骤、跳过项、报告下载地址和摘要。按 PR 编号、事件、源提交与目标提交筛选。三份下载报告的 SHA-256 均与 GitHub 公布值一致。

| 检查 | 结果 |
| --- | --- |
| [完整 CI](https://github.com/2667598938/yanshi/actions/runs/52477167245) | 失败，暂不合并 |
| [后端测试](https://github.com/2667598938/yanshi/actions/runs/52477167245/job/162342623808) | 锁文件安装、Pillow 原生回补验证、迁移与结构检查通过。pytest 1,073 项通过，5 项跳过，37 条警告 |
| [后端依赖安全审计](https://github.com/2667598938/yanshi/actions/runs/52477167245/job/162342623367) | 失败。83 个依赖，0 个跳过，Pillow 13.0.0 命中 CVE-2026-137940 |
| [前端构建](https://github.com/2667598938/yanshi/actions/runs/52477167245/job/162342623653) | npm ci、5 项 Node、1,151 项 Vitest、依赖审计与构建通过。默认跳过 1 项管理员浏览器用例 |
| [Linux 容器验收](https://github.com/2667598938/yanshi/actions/runs/52477167245/job/162342623621) | 临时容器的迁移、认证、重启、重复更新与备份恢复通过。未部署到生产 |
| [协作检查](https://github.com/2667598938/yanshi/actions/runs/52477167245/job/162342623578) | 通过。Codex task status 未计入项目 CI |
| [PostgreSQL 迁移](https://github.com/2667598938/yanshi/actions/runs/52477167264) | 通过。1 项，含旧成员关系与升级回退，未跳过 |
| [R1 身份](https://github.com/2667598938/yanshi/actions/runs/52477167298) | 通过。73 项，未跳过。独立的可选代理预览未启用 |

[锁文件审计报告](https://github.com/2667598938/yanshi/actions/runs/52477167245/artifacts/18125572599) 对应 [上游公告](https://github.com/advisories/GHSA-rr9w-vmjp-9cg9)，报告未列出修复版本。复核当日 PyPI 上游最新正式版本仍是 13.0.0。此前已提供[临时回补](../20261228-ai-pillow-backport/README.md)。本轮另建 CPython 3.12 隔离环境，构建、安装与原生组件校验通过。在本地项目虚拟环境中另外核验并装入相同构建，依赖兼容性检查及图片、附件恢复、部署兼容性等 40 项测试通过。仅安装普通锁文件的环境不会自动装入回补。保留完整扫描及失败结论，待上游正式修复后重新锁定并复验。

## 补充检查与门禁

- 隔离 PostgreSQL 17.12、Chromium 和本地测试数据上运行 11 项端到端检查。全部通过，0 项跳过。 具体测试名与结果见快照。未连接真实模型或支付服务。
- 同一前端源码在本机单独启用默认跳过的管理员用例，通过 1280 和 390 像素宽度流程。前端和后端产品文件对照候选无变化。
- 另在一次性 PostgreSQL 17.12 数据库上补跑 5 项默认环境缺少专用数据库的测试，全部通过。覆盖免费额度、跨日派发、两种取消对账顺序和赠送额度到期。使用工具提交 `6ba4a9b91f0900b63f91c1f97f674c5e1d4bbb65`，已核对 server、web 和工作流与候选无差异。保留 GitHub 原始跳过计数。
- 本机 Ruff 静态检查通过，格式检查有 2 个文件不符合规范。Prettier 检查有 52 个文件不符合规范。文件清单见快照。使用 #335 源码复跑得到相同的前端文件集合，两个后端文件与 #335 相同。未将格式偏差改写成通过。
- main 分支摘要返回保护已启用，所列必需检查为空。仓库可见规则集为空，完整保护接口返回 HTTP 403。管理员审核人数等要求尚未核实。#345 在快照时无独立审核意见，仍为草稿。项目台账追加的必查工作流仅用于状态核对，不修改 GitHub 强制设置。
- 在状态工具修复前，旧目标提交、缺少目标信息或关联提交不符时出现 4 个失败断言。修复后共 33 项工具测试通过。对 #345 数据重放仍返回 `failed`。任一提交变化都需要新证据。

## 本地复核

候选的产品检查按上表源提交执行。浏览器命令使用隔离数据库、系统 Chromium 和已安装的测试环境。回补包单独安装在临时虚拟环境。

```bash
(
  cd web
  npm run build
  npm run format:check
)
(
  cd server
  .venv/bin/ruff check app scripts
  .venv/bin/ruff format --check app scripts
)
export PATH="$PWD/server/.venv/bin:$PATH"
export COMMERCE_ONLINE_ENABLED=false LITELLM_LOCAL_MODEL_COST_MAP=True
export ROOM_CHROMIUM=/usr/bin/chromium MISTAKE_CHROMIUM=/usr/bin/chromium
bash server/scripts/check_postgres_room_migration.sh --browser app/tests/sync_conflict_browser_check.py app/tests/mistake_review_browser_check.py app/tests/mistake_images_browser_check.py -vv --tb=short
```

在本证据提交的仓库根目录复核。以下离线命令核对归档清单、候选文件树和三份工作流的源提交、目标提交与 PR 号。GitHub 测试合并对象后续可能不再保留，合并树与父提交信息已记录在快照中。

```bash
sha256sum -c docs/specification-baseline/evidence/20261229-ci-gate-343/SHA256SUMS.txt
python3 - <<'PY'
import json
import subprocess
from pathlib import Path
from tools.codex_pr_status import ci_summary, required_workflows

snapshot = json.loads(Path('docs/specification-baseline/evidence/20261229-ci-gate-343/checks.json').read_text())
head, base = snapshot['candidate'], snapshot['base_sha']
assert snapshot['merge_parents'] == [base, head]
assert subprocess.check_output(['git','rev-parse',head+'^{tree}'],text=True).strip() == snapshot['tree']
pr = {'number':345,'head':{'sha':head},'base':{'sha':base}}
required = required_workflows('2667598938/yanshi',345,[])
state, runs = ci_summary(pr,snapshot['workflows'],required)
assert set(required) == set(runs) and len(required) == 3
assert state == 'failed' and runs == snapshot['status_snapshot']['workflows']
print('Verified archived results for', head, state)
PY
```

最后一行需要 GitHub 只读访问，实时结果可能随新运行与审查变化。

```bash
python3 -m unittest discover -s tools -p 'test_codex_*.py'
python3 tools/codex_queue.py
python3 tools/codex_pr_status.py 345
```
