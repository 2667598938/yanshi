# Yanshi 全项目对账 · 2026-12-08

本报告只记录本轮可核验事实。代码合并、自动化通过、运行验收、独立审计和生产上线分开统计，不互相替代。

## 1. 基线

| 节点 | SHA |
|---|---|
| 本轮起始 main | `c5bded32` |
| 游客计时修复（首版） | `31456788` |
| 游客计时锁加固 | `f7665155` |
| 修复证据与状态文档 | `cf384204` |
| 本报告所在提交 | 以 `git log -1` 为准 |

仓库：`https://github.com/2667598938/yanshi`；生产：`https://duzhi.xin`。

## 2. 中央研发队列（101 卡）

`FOUR-CODEX-QUEUE.json` 状态：`done` 69、`review` 27、`blocked` 5。

对 32 张非 `done` 卡逐张核对 PR：

- 24 张对应 PR 已 `MERGED`；8 张对应 PR 已 `CLOSED`，无 open PR；
- 其中 6 张的 PR 末提交可在 main 祖先链找到；`#150`、`#153` 的原始 head 提交因批次合并未保留在祖先链，但对应文件内容已由批次 PR `#172` 进入 main，相关引导与目标口径测试存在；
- 因此“卡状态仍为 review/blocked”不能解释为代码未开发。剩余差距是独立验收/审计，而不是可重复开发的新功能。

本轮同步修正：`NEXT-TASK.md` 不再声称 #32 可领取；`DEVELOPMENT-BACKLOG.json` 的 D-A1–D-A5 改为“已合并、Issue 已关闭、审计待办”；队列检查点不再把 #32 列为打开的身份集成链。

## 3. 交付矩阵（1,773 项）

`DELIVERY-CROSSWALK.tsv` 逐行统计：

| 字段 | 分布 |
|---|---|
| implementation_status | `unmapped` 1502、`domain_sources_to_review` 147、`isolated_candidate` 48、`source_issue_tracked` 28、`source_gate_tracked` 26、`partial_candidate` 16、`frontend_candidate` 4、其他 2 |
| verification_status | `unreconciled` 1703、`historical_covered` 44、`targeted_runtime_passed` 16、`local_frontend_checked` 4、其余 6 |
| audit_status | `unreconciled` 1703、`verify_exact_sha_per_case` 48、`pending_independent_review` 16、`pending` 6 |
| release_status | `unreconciled` 1703、`unreleased_formal_entry` 48、`unreleased` 16、`unreleased_candidate` 5、`test_only` 1 |

结论：矩阵只有 70 行脱离 `unreconciled`，其余 1,703 行没有逐项映射到代码、测试和运行证据。**不能据此计算真实产品覆盖率，也不能把 1,502 行 `unmapped` 当作“未实现”**；它是台账未完成逐项回填。正式矩阵对账率 = 70 / 1,773，仅代表台账已核部分，不代表产品完成度。

## 4. F5 与工程不变量

- `f5-atomic-acceptance-matrix.candidate.json`：555 项，`acceptance = not_run` 为 **555/555**；该合同仍是 `spec_status: proposed_review_required` 候选。
- `f5-invariant-test-specs.candidate.json`：114 项，`acceptance = not_run` 为 **114/114**。

因此正式 F5 验收完成数为 **0/555**，不变量正式通过数为 **0/114**。本轮新增的浏览器/接口证据只能作为对应场景的候选运行证据，不能冒充逐编号正式验收。

## 5. 本轮修复的真实缺陷

1. **游客/本地计时双标签重叠（#160）**
   - `web/src/stores/timer.js` 的 `start()` 现在在 Web Locks 原子互斥下复查持久化快照；第二个标签返回“另一个标签页正在计时”，不再各自写入重叠记录。
   - 超过单颗上限（180 分钟 + 5 分钟余量）的崩溃残留会被清理，不永久占用计时入口。
   - 真实 Chromium 双标签：仅 1 次开始、1 条 `guest_local` 记录、`outbox=0`。
   - 证据：`docs/specification-baseline/evidence/20261208-guest-timer-two-tabs/`。
2. **空库端到端脚本不可自包含**
   - `server/scripts/e2e_smoke.py` 在无预置房间时自建临时公开房并在结束时解散；AI 未配置时标 `SKIP` 而非伪造通过。
   - 空库实跑 18 通过、0 失败、1 外部阻断。
   - 证据：`docs/specification-baseline/evidence/20261208-api-e2e/`。
3. **管理台账与已合并现实脱节**
   - 身份 D-A1–D-A5 的 Issue #22–#26 已关闭、PR #32/#174 已合入，原台账仍写 `local_progress_unverified`。
   - 已修正 `NEXT-TASK.md`、`DEVELOPMENT-BACKLOG.json`、`AUDIT-BACKLOG.json`、`FOUR-CODEX-QUEUE.json` 的对应状态与检查点。

## 6. 本轮验证结果

| 项目 | 结果 |
|---|---|
| 后端全量 pytest | 485 passed / 1 skipped / 0 failed，511.76s |
| 前端全量 vitest（首轮） | 128 files passed / 1 skipped；733 tests passed / 1 skipped / 0 failed |
| 前端生产构建 | `npm run build` 退出 0 |
| Ruff | `ruff check .` 0；`ruff format --check .` 191 files formatted |
| Prettier | `prettier --check src tests` 通过 |
| Alembic | `upgrade head` + `check` 无新操作 |
| 空库 API 全链路 | 18 passed / 0 failed / 1 skipped（AI 未配置） |
| 本地浏览器 | 管理员登录进入 `/admin`；游客任务新建并在刷新后保留 |
| 生产浏览器 | `https://duzhi.xin/login` 200，登录表单渲染 |
| npm audit | 0 high，5 moderate |
| 部署脚本语法 | `deploy.sh` / `backup.sh` / `ci-smoke.sh` `bash -n` 通过；compose YAML 可解析 |

最终提交上的前端全量复跑结果见 `PROJECT-STATUS.md` 或该提交的 GitHub CI，不在本报告里重复旧日志。

## 7. 生产发布状态

只读核验（`docs/specification-baseline/evidence/20261208-production-check/`）：

- `/` 200，`/health/ready` 200 `ready`，`/api/v1/ping` 200 `0.3.0`；
- `/health/version` 404，`/version.json` 返回 HTML；
- 因此生产镜像早于当前 main，无法回读 `RELEASE_SHA` 与镜像 digest；
- 仓库 Actions secrets = 0、variables = 0，`DEPLOY_ENABLED` 未配置；
- `cf384204` 的 main CI 成功（[48061916359](https://github.com/2667598938/yanshi/actions/runs/48061916359)）；镜像发布运行 [48063739990](https://github.com/2667598938/yanshi/actions/runs/48063739990) 的 `images` 作业成功、`deploy` 作业 skipped。

结论：**代码可构建、可发布镜像，但生产未更新**。HTTP 200 不能等同于全功能正常。生产部署需要 Azure OIDC 凭据/VM Run Command 权限，属于当前执行环境不可获得的外部权限。

## 8. 外部阻断与剩余人工事项

1. GitHub token 缺 `workflow` scope，CI 的 Ruff/Prettier 门禁无法推送；本地检查已通过。
2. 生产部署：缺 `AZURE_CLIENT_ID` / `AZURE_TENANT_ID` / `AZURE_SUBSCRIPTION_ID` secrets 与 `AZURE_RESOURCE_GROUP` / `AZURE_VM_NAME` variables，且无服务器执行权限。
3. AI：本环境无真实模型供应商/计量配置，`/ai/chat` 返回 409“平台模型计量与结算尚未启用”；语音、联网、供应商账单同属外部配置。
4. 独立审计：V-A1–V-A5 仍 `awaiting_evidence`，Issue #27 未指派独立审计人；单执行者自查不能替代。
5. 真实设备人工验收：`docs/acceptance-checklist.md` 中 T01–T55 绝大多数仍为“未测”，包括 SMTP 送达、七牛、真实多设备同步、音视频设备权限等。

## 9. 当前结论

- **代码开发（已合并范围）**：自动化与本地运行通过，本轮未发现新的阻断性缺陷；但 1,703 行需求仍未完成逐项代码/测试映射，不能称全需求开发完成。
- **可发布**：代码、构建、迁移、自动化测试与镜像构建链路可用；生产配置不完整。
- **正式验收**：未完成。555 项 F5 与 114 项不变量均为候选 `not_run`，1,773 行矩阵仅 70 行完成台账对账；T01–T55 人工验收绝大多数仍“未测”。
- **生产上线**：未完成。线上仍是旧镜像，部署被外部凭据/权限阻断。

在上述外部事项完成前，不能把项目标记为“正式交付完成”，也不能用单执行者报告替代独立审计。

## 10. 2026-12-08 扩展范围补充（后续提交）

新增并已提交的真实业务切片：

- **商业化**：`commerce_products`、`commerce_orders`、`commerce_payments`、`commerce_payment_events`、`commerce_refunds`、`commerce_ledger` 六张表；会员/Token 商品、幂等订单、沙箱支付、同一支付只履约一次、会员/Token 发放、退款审核、财务汇总。真实微信/支付宝仍因商户凭证与适配器联调未完成保持关闭。
- **客服工单**：`support_tickets`、`support_messages`；用户提交/查看/补充，后台回复、内部备注、状态与优先级流转、附件归属校验、公开回复站内通知。
- **前端入口**：会员页购买入口、`/orders` 订单中心、`/support` 客服中心、`/admin/commerce` 与 `/admin/support` 后台页面。
- 运行说明：`docs/operations/commerce-support-operation.md`。

验证状态：新增后端定向测试 6 项通过；后端全量 `489 passed, 1 skipped`；空库迁移通过；前端生产构建通过；本地 Chromium 完成会员购买→沙箱支付→履约→客服工单→后台查看的浏览器闭环（`evidence/20261208-commerce-support-browser/`）。真实支付、真实退款、真实商户账单和独立审计仍未完成，不能计入正式验收通过。
