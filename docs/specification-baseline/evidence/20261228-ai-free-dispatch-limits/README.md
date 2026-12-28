# AI-GW-20 · 免费请求派发前复核当日限额

规范为 `89aee4c75d0fcfc61aec987359e27d28b3112d67`，代码父为 [#268](https://github.com/2667598938/yanshi/pull/268) 的 `e22d8f5fec0304ea18e7c79c86e4f8160b5fa8be`。本批代码 `b545bdf2d03a0dbb88b2f1e8cd3344be792a1979`，正式独审待办。按 AUTH-AI-STACK-20261228 串行整改。交付提交另含文档及台账，须在 PR 回读。

## 复现与修复

同一用户先完成一笔用量已确认、供应商账单待核的免费调用，再预留第二笔。在工作线程领取第二笔前使用管理员接口收紧策略。原版仍返回 done，八种情形分别为默认次数、专属 Token、平台日预算、渠道日预算、模型日预算、币种变化、单次上限降低和删除。以日预算为例，首笔待核 4，加本笔 4 超出调低后的 7。

- 预留、派发及确定未发送的备用转移共用限额检查。在配置锁内排除本次原预留再计算一次。用户按已核 Token 或保守上限计，成本按已关联账单或预留计。策略不再满足则停止派发，释放未发出的这一笔。原请求的待核成本、请求标识和账本保留。
- 正例以第一笔合成账单 1 加本笔预留 4 恰好占满 5。即便单次上限调高至 6，本笔依然只占 4。管理员改价、合成零账单和未核成本各自独立。
- 无新迁移、用户费率、生产配置或新接口。回退会恢复排队时策略变化未被核对的风险，应先停止相关派发。对免费派发增加两次额度聚合查询，未完成生产容量评估。未验证锁等待跨 UTC 日的时钟边界，后续单独核对。

## 现场与独审

2026-12-28 09:42 UTC，Owner 提供的旧环境核查记录显示八个工作树均干净，stash 为空，#264–268 本地、远端及 PR 头一致，未发现需转移的成果。旧环境本轮无法直接访问，历史工作树保持原状。

新环境初始没有 checkout。默认 Git HTTPS 身份返回 403，使用仓库所有者的 GitHub 连接核对引用和 Git 对象，用公开归档和逐提交差异恢复浅工作树。对恢复的提交逐一比对原始 SHA 和树，#268 树为 `ad009f442f66f56a9792cab003f99b65f954a5c6`。20 个 integration/ai-* 引用已对齐，#263 到 #268 增加 12 提交。[五册 25 项核验](verify-manifests.txt)通过。#268 代码是 `1545b3a3f9be1450ac4152c874797959b6691849`，其后才是含交接的交付提交。固定规范的原始文件入口读取失败后通过 GitHub 连接复查了同一 SHA 的入口和管理文件。代码从网关直父接续。

[远端记录](remote.json)涵盖 #255–268 的分支、PR 基线、实际 Git 父、审查和按事件分查的工作流。未见正式审查。#259 的 AI-GW-10 仍待审，后继卡依赖未解除。任务快照 1951 成功。[CI 725](https://github.com/2667598938/yanshi/actions/runs/52264363602) 手动触发，后端、前端、管理规则和临时容器通过，独立审计失败且上传成功。下载制品 18037596866 并校验 ZIP 与内部 JSON，见远端记录。main 受保护，详细保护接口 403，新增必需检查需管理员核实。未改设置。

## 供应商与依赖

- [公开资料复查](public.json)中天翼 Chat Completions 页摘要未变，输出仍含推理，258/256 保留失败。另两页摘要有变化，重新检查正文，Xing-VL2.0 专用路径仍列图片，Anthropic /v1/messages 未找到图片支持声明或此次 400 原因。原 OpenAI 兼容视觉证据单列。未获取供应商对超限的解释。
- 使用 AI-GW-17 的 check_catalog.py 比对[公开价目与历史目录](catalog.json)，44 个 ID 相同。未获渠道及时间段对应的异名映射。无可追溯到这两家历史调用的脱敏请求 ID 与账单行、实扣、币种、计费模型组合，保留未知。腾讯免费权益、到期和后付费开关仍未核实。未读取账号、使用会话凭据、发起真实推理或重试。
- [PyPI](https://pypi.org/pypi/Pillow/json) 和 [官方稳定版](https://github.com/python-pillow/Pillow/releases/latest) 仍为 13.0.0，[OSV](https://osv.dev/vulnerability/GHSA-rr9w-vmjp-9cg9) 标至 13.0.0，未列修复版本。官方提交 f1d7ae17507a9131ee5f7599dd045a6ef4d40e08 的签名已再核。按 server/scripts/pillow_backport.py 在 CPython 3.12.14、Linux x86_64 重新构建、安装及核对 native，wheel SHA-256 为 `a15d707931fb2ee0c9fd74dd4a72bd67f27d846612a4782d92cc3ad1b6156a38`，pip check 通过。未取得旧工作区 ZIP，不声称验证旧包。
- requirements.lock 的 SHA-256 为 `ccdd296cade5569ccb6935dac47f18f787e6ad7a9c4b7e08e3a2265aeb51c122`。pip-audit 2.10.1 原命令退出 1，83 个依赖中仅 Pillow 13.0.0 命中 CVE-2026-137940。[报告原文](pip-audit.json)与 CI 725 下载内容逐字一致，SHA-256 同时符合 [AI-GW-15 摘要](../20261228-ai-pillow-backport/audit.json)的 raw_json_sha256。只安装锁文件仍为原版。保留回补及发布阻塞。

## 本地复测

在 server 使用哈希锁和回补，PG 另装 requirements-postgresql-ci.lock。测试环境单独安装 pytest-xdist 3.9.0。PostgreSQL 17.12 使用无网络容器和独立 Unix 套接字。第一次 createdb 赶上初始化临时服务退出，返回 shutting down。正式进程就绪后建库、升级至 051e0f7d3c86、alembic check 通过。钱包用 AI_WALLET_TEST_DATABASE_URL 指向一次性数据库，每例独立 schema。并发额度测试单独使用空库迁移后的 YANSHI_TEST_POSTGRES_URL。仅使用合成数据与本机 TLS 夹具。

```sh
python -m pytest -q -n 3 --tb=short app/tests/test_ai_free_dispatch.py
python -m pytest -q --tb=line app/tests/test_ai_{gateway_failover,isolated_wallet,supplier_budget}.py -k 'free or fallback or pre_send or native'
# 下两条分别配置上面对应的 PostgreSQL 测试 URL
python -m pytest -q -n 3 --tb=line app/tests/test_ai_{free_dispatch,isolated_wallet,supplier_budget,wallet_statements,wallet_statement_regression,gateway_failover}.py
python -m pytest -q --tb=line app/tests/test_ai_free_quota_postgres.py
python -m pip_audit -r requirements.lock --progress-spinner off --format json -o "$REPORT"
```

#267 的 CI 724 后端作业取消，迁移 85 另行成功，复下载迁移制品 18034498743 并核验摘要，postgres-room.xml 仅 1 项通过，与本地 PostgreSQL 网关回归分开记录。各次回归存在重叠，不相加。仓库根目录执行 python3 tools/codex_queue.py、python3 -m unittest discover -s tools -p 'test_codex_*.py' 及 git diff --check。Ruff 0.17.8 检查本批两个 Python 文件及其格式。

[测试输出节选和退出码](test-results.txt)记录原版 8 失败、1 通过，修复后 SQLite 定向 9 通过，相关扩展 39 通过、80 未选。PostgreSQL 六文件 141 通过、8 警告，独立额度并发 1 通过。静态队列、28 项管理测试、差异与 Ruff 检查通过。未重跑全仓或生产验收。
