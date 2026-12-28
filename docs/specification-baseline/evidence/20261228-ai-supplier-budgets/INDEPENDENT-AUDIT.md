# AI-GW-12 候选独立只读审计

- 仓库：`2667598938/yanshi`
- 候选分支：`integration/ai-supplier-budgets-dec28`
- 当前代码及测试候选：`890bf597c513f060994502806230e9852e39b7b3`
- 当前直接父提交／初审候选：`1061b7b978eab36d187cd06d2407cd9de5e5d225`
- 当前候选树：`bfcf212a309ee8f43cbf218ed99e25cc00afb343`
- 初审候选直接父提交：`c13038791b0d3ba78fbd1420c7ac1dd0d5f87c0b`
- 初审候选树：`f7eede316e41d6704da93cd25caec1c4e69397a3`
- 规范基线：`89aee4c75d0fcfc61aec987359e27d28b3112d67`
- 审查者：`/root/next_slice_review`，未参与本候选实现，仅只读审查与本记录编写。
- 初审核查时间：`2026-12-28T06:47:45Z`；增量复核时间：`2026-12-28T06:52:32Z`；运行证据终审时间：`2026-12-28T06:53:22Z`。

## 结论和范围

对上述固定候选的差异、相关钱包与路由调用链、管理员权限和已完成的本地测试日志进行独立审阅，未发现本次范围内的 blocker 或 major 缺陷。结论为 **bounded_pass / 本批本地回归通过**。这是代码边界及已观察证据的有限审计，不是生产放行、真实供应商账单核验或完整项目结案。审查者没有代实施者重跑测试；下列运行结果来自实际读取的日志，不作为审查者亲自执行测试的声明。

审查范围包括额度扣减模式独立供应商三级支出预算、运行 JSON 成本快照、派发前复查、已发送未知费用保留、确认未发送时释放、备用转移、供应商账单匹配、管理员策略与统计 API，以及后台复用预算编辑组件和固定价目回退诊断。公共用户价目、用户钱包单位和账本规则仍沿用既有合同。

## 已核对的边界

1. **策略启用及权限**：默认没有独立命名空间策略时保留原行为；任一 `ai_supplier_limits:` 策略存在即要求完整的平台、渠道及模型策略，同币种、未暂停且具备模型单次上限。新读写路由继承管理员路由的 `get_admin` 依赖，普通用户不能操作。配置写入有审计。
2. **原子预留与用户费用隔离**：`ai_routing.select_model` 在 `begin_run` 中取得配置锁，成本检查、成本快照、用户额度预占及运行创建在同一事务提交。既有用户锁继续约束同用户的幂等键。成本以保守上限记录，未以估算或账单反向修改用户额度。
3. **派发复核及历史敞口**：派发前重新检查三级策略、预算降额、暂停、超额账单与快照 UTC 日；聚合排除本运行后再加入本次上限，避免双算。启用新策略时，无快照的排队请求被拒绝；当天既有已出站旧请求无实付或币种证据时计入未知并阻断新增支出，不按零成本处理。
4. **币种与账单**：账单匹配可使用运行成本快照的币种；缺供应商费率仅意味着缺估算，不阻止以明确的运行时币种核账。零账单通过 `coalesce` 替换上限。账单超上限显示 `ceiling_exceeded`，首次成功匹配审计触发匹配当日停发，重放不延长停发。保留原有三类匹配歧义与唯一关联约束。
5. **取消及锁序**：有成本快照的终态处理在任何运行修改及自动 flush 前取得配置锁，沿用用户锁 → 配置锁 → 运行修改的顺序；请求头回调的配置锁 → 运行写入不形成反向用户锁依赖。已发送失败、取消及费用未知均保留成本；只有确定未发送且清除 `dispatched_at` 才释放成本。
6. **主备切换**：仅既有传输层确认未发送时进入备用逻辑；核对原主备绑定、版本、授权和用户费率后，在同一事务检查备用三级预算并转移原唯一快照。JSON 采用整体赋值；切换结尾使用更新后的 `run.policy`，不会被旧局部快照覆盖。失败事务回滚后仍可按原渠道确认未发送并释放预占。
7. **前后台边界**：成本快照仅出现在管理员单笔核对中，公开收据没有供应商预算、请求 ID 或实付字段。后台组件复用编辑行为，供应商预算与免费额度使用不同 API、配置键及统计；供应商范围不提供用户 Token 策略。概览区分草稿与已发布价目，已发布零费率有效，停用和已删除渠道不作为可用模型诊断。

## 初审时实际观察的验证证据

| 日志 | 实际摘要 | 适用限制 |
|---|---|---|
| `first-sqlite.log` | 5 failed、10 passed | 初次测试装配遗漏 `db.info["settings"]`；保留失败历史，不计为通过。后续已修正装配。 |
| `sqlite-budget.log` | 18 passed、5 warnings | 修正后的早期预算集；候选随后增加的三项不由此日志证明。 |
| `pg-budget.log` | 26 passed、9 warnings | 前一阶段预算、取消锁序及带数据迁移回滚合成集；不能声称覆盖最终新增三项。 |
| `pg-budget-final.log` | 21 passed、5 warnings | 最终预算集，覆盖新增并发、确认未发送释放和配置诊断等边界。 |
| `admin-workflow.log` | 25 passed | 管理后台定向 Vitest 工作流。 |
| `backend-full.log` | 截至初审时仍在运行 | 无最终摘要，状态为 pending，不能计为通过。范围为后端 AI 扩展集。 |
| `frontend-full.log` | 截至审查时仍在运行 | 暂见开发服务器连接被拒绝诊断输出，无最终摘要；不据此认定通过或判定最终失败。 |

候选新增的取消并发测试同时覆盖渠道流控与无渠道流控但有供应商预算的分支。代码审查还核对了双用户竞争一个全局预留、备用预算不足或币种不符时回滚、已知输入输出固定费率预检，以及草稿、零费率和渠道状态诊断案例。`git diff <parent> <candidate> --check` 实际执行通过。以下增量复核追加初审后完成的证据，不将初审时未结束的运行追记为当时已通过。

完成日志 SHA-256：

```text
5d316eea3ac03e646c34a4e62be01d550d26329b25b86d0cf572430a3adc523e  first-sqlite.log
1979f7e50446f79b73ed0ba28699b84ad2c2436221c229285e4a3e32429fa6bc  sqlite-budget.log
490f597436738c01174bf99bdb99ab011485ed705f120fd1bed779a9da2254a7  pg-budget.log
ab38be1262a4c463500d992f900a2817c714af940326bf4f53dc041054aea725  pg-budget-final.log
e92cd17082de771277efb2031bd1c51de3054bc85762c7e10e6df138ecf48471  admin-workflow.log
```

## 890bf59 增量复核

复核 `1061b7b978eab36d187cd06d2407cd9de5e5d225..890bf597c513f060994502806230e9852e39b7b3`，后端业务源码没有变化，只有以下三个文件变化：

- `server/app/tests/test_ai_platform_gateway.py`：旧概览整体字典断言失败，因为返回值新增 `wallet_configuration`。修正为先精确断言新字段的五个空状态值，再保留旧字段原有断言，不削弱原验收。
- `web/src/views/admin-ai/FreeAIPolicyPanel.vue`：策略范围选择器增加 `aria-label="策略范围"`，提供明确且稳定的可访问名称。
- `web/tests/ai-admin-browser.test.js`：扩展桌面及手机 Chromium 流程，通过真实本地后台 UI 依次保存平台、渠道和模型策略，检查 PUT 成功、无用户范围选项、供应商统计无 Token 展示，以及页面无水平溢出。每个宽度使用新的合成数据库，仍为本地 TLS 供应商替身，浏览器阻止外部来源请求。

首次扩展浏览器运行 `browser-final.log` 在 `get_by_label("策略范围", exact=True)` 定位时超时，失败原件保留。加入明确可访问名称并重建后，`browser-verified.log` 最终为 1 passed；该单项要求 1280px 与 390px 两个流程都输出成功标记。新增浏览器部分证明三级预算可以通过 UI 保存，不据此声称示例单次上限已经通过真实生成成本预检或真实供应商联调。

| 新增或结束的日志 | 实际摘要／状态 |
|---|---|
| `backend-full.log` | 首轮 1 failed、324 passed、3 skipped；唯一失败为上述旧概览断言。失败历史保留。 |
| `backend-final.log` | 修正后的 AI 扩展集在 06:52:32Z 复核时尚无最终摘要；完成结果见下文运行证据终审。 |
| `frontend-full.log` | 139 test files passed、1 skipped；834 tests passed、1 skipped。期间连接开发端口被拒绝的诊断输出没有成为最终失败。该日志发生在选择器 aria-label 增量之前，最终选择器由下面浏览器重测覆盖。 |
| `browser.log` | 原浏览器工作流 1 passed，不含最终新增三级策略保存步骤。 |
| `browser-final.log` | 首次扩展浏览器 1 failed，原因是上述精确标签定位超时。 |
| `browser-verified.log` | 修正选择器后扩展浏览器 1 passed，覆盖 1280px／390px 三层预算保存。 |
| `build.log`、`build-final.log` | 两次构建均出现成功 `built` 摘要；最终构建包括可访问名称修正。保留动态／静态导入混用的打包警告。 |

增量 `git diff 1061b7b..890bf59 --check` 实际执行通过。增量审查未发现 blocker 或 major。

### 运行证据终审

`2026-12-28T06:53:22Z` 再次实读完成日志，最终后端 AI 扩展回归 `backend-final.log` 为 **325 passed、3 skipped、27 warnings，177.81 秒**。本日志是 AI 用例及迁移一致性扩展范围，不是全项目所有后端测试的全量通过声明。三个跳过为一项 PostgreSQL 免费额度并发及两项 PostgreSQL 取消锁序 opt-in；两项取消分支已有 `pg-budget.log` 的独立 PostgreSQL 合成集通过，免费额度并发单独重跑的 `pg-quota.log` 为 **1 passed、1 warning，0.20 秒**。本次单跑使用新合成 schema 的说明由执行者提供；审查者实读日志确认通过摘要，未另行运行或访问真实数据库。

最终前端全量 Vitest **834 passed、1 skipped**，默认跳过的 Chromium 流程由 `browser-verified.log` 单独启用运行，**1 passed** 并覆盖 1280px 和 390px 的三级预算 UI 保存。最终构建成功。保留遥测库、Alembic 配置、SQLite datetime 适配及构建导入方式警告，不称为无警告通过。首次后端 API 返回值断言失败和首次扩展浏览器标签定位失败仍按上表保留。

运行证据终审时当前 HEAD 仍为 `890bf597c513f060994502806230e9852e39b7b3`，未出现业务代码或测试差异；仅有待整理的文档与交接证据变更。代码审计和上述本地回归范围可结案为 bounded_pass，生产和真实供应商门禁仍未通过。

新增完成日志 SHA-256：

```text
0c6233e216fb1bd79890669510794923b045e7d3d3d317a84623b3f81098bcf0  backend-full.log
6aedd84fd27fbe23a2e1e9e56a05e7ed865ab4a53dfebf2093926eb257a4a9fb  frontend-full.log
569092625daaf30297da1461ff4a600390834139fef0c5a6e00e1cab7cc2661c  browser.log
476c6e425e114c06347804e3134ec24774ef86defc742bacdc0f6ff8aa0cd1d8  browser-final.log
2da931e0c0be6bd867ebe26ca8e74ef4038ad05274afcf584011bc981b86be71  browser-verified.log
164031750c3c65e9a53f8a4f2f87897f7ade8a6494d8eccbe3d45a1d8005c721  build.log
9816a8e26562cf698f6d5c1c963c0b2278956809c0eb25a45ffc44a38c632120  build-final.log
5330b28e265fca702a4b1df36bc829677c2f88bbdda7ecae19a94c367acfe535  backend-final.log
fb6f21df986c6ed400207c28ce84ff59ed8410054362b9c70c13bc8b2ac5d91a  pg-quota.log
```

## 限制及后续门禁

- 本批后端 AI 扩展集、前端全量 Vitest、最终构建、双宽度扩展浏览器及独立 PostgreSQL 项已有上述完成摘要；未执行全项目其他后端业务测试，不扩大结论范围。
- 成本预留和聚合复用 `AIWalletRun.policy` JSON，没有新增表或索引。聚合会在配置锁内查询历史运行；未进行生产体量的 JSON 扫描、索引效果、锁等待或高并发压测，不能据本地合成通过宣称生产容量已达标。
- 无独立策略时原钱包行为仍然存在；管理员首次保存预算前，应理解其将全局启用完整三级预算的要求。固定用户费率回退仅增加诊断，未被自动禁用或重定价。
- 供应商单次上限由管理员核实。输入输出两档固定费率估算不代表缓存、分组、阶梯及其他真实套餐的计费结果。没有真实供应商账单核验，缺币种的历史请求不会被伪造回填。
- 未执行真实供应商请求；未新增 678 付费测试，未将腾讯目录权限视作免费生成授权，未进行天翼真实联调。没有生产密钥、真实用户数据或供应商凭据进入本审计材料。
- 未验证生产网络、混合版本多实例运行或生产迁移发布；合并和部署未授权。

## 初审候选 1061b7b 逐文件 SHA-256

```text
01be0cd7c2d38d529449e0a1448ec9841319fd4aabceb16e2638a8312a339b70  server/app/routers/ai_admin.py
174bf0ee8b43aaef80a99c7815e1928e06d10b47b5d6ac55448cfd26e6fdca4b  server/app/services/ai_supplier_budget.py
63b0eed2f59234ffb2881bf9ab89eff7c512c03f8ba2db383156f627018ee076  server/app/services/ai_usage.py
6b2b20cbaa880e84441410369bd65f7c01cf0a133d4423758d9013be46b1fe03  server/app/services/ai_wallet.py
f4cdce910970967809aae4e06287eb278a2be23a898ed9d2edbc6e75d22d15b5  server/app/tests/test_ai_supplier_budget.py
a405dbf1b1da2699e0753c94495e6250a27c10a6f1bfc5ee49bd32e3f6d129bb  server/app/tests/test_ai_wallet_statement_regression.py
91be9dabdec9ae0e16f6dab19950e3515ddf659c5810605eea354913b1186951  web/src/api/aiAdmin.js
920f8280483d5628975e267050a0adb1500bdc098948311b3c9d65db8d51bbd9  web/src/views/AdminAIView.vue
5f13967e21d0cfa6b00b0388ae36d188fd442b630e03bf064d581758e4e9aa1a  web/src/views/admin-ai/FreeAIPolicyPanel.vue
44ae22ac14f053d49989fda889f1561e902a7ca3cd8754c21cb668b33dc87201  web/src/views/admin-ai/OverviewPanel.vue
8b17bdeea5c3117fe568d4349844ad9847a17074d6f83542d0f32ed339407dac  web/tests/ai-admin-workflow.test.js
```

当前候选 `890bf597c513f060994502806230e9852e39b7b3` 相对初审候选仅下列三个路径变化，其余上述文件摘要相同：

```text
f896ad2107f578868acd49ea4af8697737c22cd18fbed8ba9f4f818ab5393d5d  server/app/tests/test_ai_platform_gateway.py
8302bc37b64a16de80efdb4b946a7631881d624480ce0100742ebb28d22e5ef5  web/src/views/admin-ai/FreeAIPolicyPanel.vue
ce7d45aa98c7fc12be868f0239e75505588a88d2c8b18b456dfa814cdcb497de  web/tests/ai-admin-browser.test.js
```
