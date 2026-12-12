# 全站改版与 AI 分支的集成检查

[开发导航](README.md) · [开发顺序](next.md) · [逐文件清单](pr-paths-2026-12-12.csv) · [历史设计和验收](../history/unbound.md)

2026-12-12 对照 [main · 89aee4c7](https://github.com/2667598938/yanshi/commit/89aee4c75d0fcfc61aec987359e27d28b3112d67)、[#230 · 82329dec](https://github.com/2667598938/yanshi/commit/82329decb6ee7ae238042fa256ab4f87926cc8eb)、[#231 · e213deff](https://github.com/2667598938/yanshi/commit/e213deff30a1def3612bed34a6605f02fb3816a1) 与 [#232 · 740a93f6](https://github.com/2667598938/yanshi/commit/740a93f65554d3aea78f3887fbdc5ba7150bc407)。静态试合在本地进行，运行测试使用临时数据库，原分支未改动。

> 本页前半部分保留 #236 出现前的双分支分析。接手时先看[三分支迁移检查](recovery-2026-12-12.md#三个迁移头如何处理)、[同名改动与冲突清单](recovery-paths-2026-12-12.csv)和 [#230 日志复现](#230-日志测试顺序)。

## 先处理迁移分叉

**直接同时带入 #230 和 #231 的两份新增迁移，现有单头升级命令将无法选择目标。** [邀请码提示脱敏](https://github.com/2667598938/yanshi/blob/82329decb6ee7ae238042fa256ab4f87926cc8eb/server/alembic/versions/f7a1c9e2b3d4_invite_hint_masking.py)和 [AI 会话分支](https://github.com/2667598938/yanshi/blob/e213deff30a1def3612bed34a6605f02fb3816a1/server/alembic/versions/51db6b2c73a8_ai_conversation_branches.py) 都声明 `down_revision = "e3f4a5b6c7d8"`，它们改动不同文件，普通文本合并不会提示这处问题。

| 迁移集 | 脚本数 | Alembic 读出的迁移头 | 单头检查 |
| --- | ---: | --- | --- |
| 固定主线 | 58 | `e3f4a5b6c7d8` | 通过 |
| 主线加 #230 | 59 | `f7a1c9e2b3d4` | 通过 |
| 主线加 #231 | 59 | `51db6b2c73a8` | 通过 |
| 主线同时加 #230、#231 | 60 | `51db6b2c73a8` 和 `f7a1c9e2b3d4` | `get_current_head()` 抛出 `CommandError` |

复核方法为保留主线的全部迁移脚本，按组合覆盖候选变更，逐组调用 `ScriptDirectory.get_heads()` 和 `get_current_head()`。#230 同时改了三份既有迁移，需逐份检查升级过的库与空库最终是否一致。#232 没有迁移变更。

[主线 CI](../../.github/workflows/ci.yml) 和 [阿里云脚本](../../deploy/aliyun/deploy.sh) 都执行 `alembic upgrade head`。接入第二条迁移时，应保留两条历史，核对独立性后增加合并迁移。先在隔离环境分别从空库、原主线、只应用 #230 和只应用 #231 的数据库升级，核对 `alembic heads` 只返回一项，再查模型差异、原会话读取和邀请码兼容性。双分支的多头失败已在[隔离复核记录](https://github.com/2667598938/yanshi/pull/235)中确认。正式候选的升级与回退仍需复验。

## #230 有哪些文件要手工处理

比较 [共同祖先 c206e219](https://github.com/2667598938/yanshi/commit/c206e219f35026ea460ee77f0e3dd81d1520bc66)、固定主线和 #230 完整树。309 个变更路径中，**52 个文本冲突文件和 6 个双方新增文件**需优先人工核对。其余变更仍需回归。

| 位置 | 与主线一致 | 仅候选变更 | 三方文本自动合并 | 文本冲突文件 | 双方新增且不同 | 冲突块 |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Web | 62 | 97 | 5 | 47 | 6 | 93 |
| 服务端 | 12 | 61 | 3 | 2 | 0 | 5 |
| 部署 | 2 | 2 | 1 | 2 | 0 | 5 |
| 文档 | 5 | 1 | 0 | 1 | 0 | 1 |
| 合计 | 81 | 161 | 9 | 52 | 6 | 104 |

在[逐文件清单](pr-paths-2026-12-12.csv)中过滤 `pr=230`，再按 `merge_230` 选取所需集合。冲突块只计入三方文件的差异数，不与文件数相加。

| 筛选值 | 如何处理 |
| --- | --- |
| `same` | 版本与主线一致，包含双方都已删除的旧样式。无须重复引入。 |
| `pr_only` | 主线与共同祖先在此路径相同。先按业务归组，再检查依赖和测试。 |
| `clean` | 双方均修改的 61 份存量文件中，9 份能自动合并。仍需复核路由、计费、公告、容器配置和测试。 |
| `conflict` | 先看事件、同步、部署和交接记录，再处理公共导航和页面。统计页有 10 处，任务页有 7 处，学校主图有 5 处。 |
| `add_add` | 核对登录样式、校园相册、日负荷、周计划、流体视觉和支付渠道测试，分别保留有效行为。 |

用 Git 2.49.0 对每份三方文件核对 Git 对象后执行 `git merge-file --stdout --diff3 <主线文件> <共同祖先文件> <候选文件>`，读取退出码和冲突标记数量。已核对同名新增文件的两侧对象。这是单文件试合，后续分支更新、路径移动或合并顺序变化都需要重算。

## AI 交叉改动

先按[原始盘点](inventory-2026-12-12.md)处理 #232 和 #231 的五个冲突块，再看 #230。切勿将旧版文件直接覆盖到已经通过组合测试的 AI 版本。

| 比对 | 同名变更路径 | 其中 #230 已与主线一致 | 双方仍各有改动 |
| --- | ---: | ---: | ---: |
| #230 与 #231 | 10 | 3 | 7 |
| #230 与 #232 | 5 | 2 | 3 |

- 三个 PR 都改过 [AI 计费](../../server/app/services/ai_wallet.py)和[会话页面](../../web/src/views/AiView.vue)。在同一候选上检查长历史、会话分支、心跳、断流、取消和结算。对照原始主线自动合并成功也要重测。
- 另有六个路径需对照。#231 涉及部署说明、交接台账、AI 预览、前端 API、AI 样式。#232 涉及服务端配置。保留各自的配置约束和验收证据。
- #230 的 [后端测试日志](https://github.com/2667598938/yanshi/runs/148869880498)有一项日志捕获失败。保留同步清理和客户端全量恢复断言，单独回放和全量回放都通过后再提交集成候选。

## 收口顺序

1. 先按[缺陷回放](regression-2026-12-12.md)保护交易、游客数据、登录和错题队列。处理 #230 的账号同步时先带上这些回归。
2. AI 集成按上述顺序执行，确认迁移图、用户权限和计费结果。处理 #230 的交易、配置与迁移时复查单头升级。
3. 依次核对公共导航、学习页、后台和动效。旧页面逐项查[历史证据](../history/unbound.md)。#230 中五份旧路径运营说明按 CSV 的 `path_after_organization` 映射处理，避免重复创建。
4. 保留原 PR 和证据。集成变更从最新主线创建独立分支，遵循[积压 PR 决策](../adr/0001-backlog-merge-policy.md)，按新提交重跑 CI 与独立审查。

## 整理分支与其他开放 PR

对 [#235](https://github.com/2667598938/yanshi/pull/235) 与其余 28 个开放 PR 逐一试合。下表每行都从相同的整理候选出发，不把前一次的结果带到下一次。核对用的版本见[原分支清单](branches-2026-12-12.csv)与[累计修复增量](recovery-2026-12-12.md)。

| 对照对象 | 试合观察与处理 |
| --- | --- |
| #231 | 两边原本都在交接列表开头添加记录，唯一冲突是 [HANDOFF-REGISTER.json](../specification-baseline/management/HANDOFF-REGISTER.json)。将本轮整理记录按时间追加在列表末尾后，两个方向的试合均保留原 47 条、AI 交接 1 条及整理记录。 |
| #232、#236 | 分别与整理分支试合，均无冲突，文档和迁移图检查通过。两者互相试合仍有 7 个文件冲突。 |
| #233 | 原稿位于 `docs/`，直接合入会重复引入后台手册。Git 未报文本冲突，但其 12 个相对链接指向 11 份已移动的文档。保留[原始候选](https://github.com/2667598938/yanshi/blob/a660622df7d1c86209b809d41ea81868005c9a6f/docs/admin-development-operations-handbook.md)供追溯，使用[运营目录内的整理版](../operations/admin-development-operations-handbook.md)。 |
| #228、#230 | 分别与整理分支试合出现 9、58 个冲突路径，与它们各自对照主线的数量一致。实际接入时复查已移动的运营说明和当前交接。 |
| #206–#227 | 22 个草稿按既有父子关系保留。直接拿分支头与整理候选试合，每个有 7 至 20 个冲突路径，包含从父分支继承的变更。部分旧队列会把执行权改回历史任务，按[历史场景索引](../history/unbound.md)提取缺失成果，避免整条链覆盖当前交接。 |

### #230 日志测试顺序

**在同一个 pytest 进程中先执行迁移，可能使后面的同步清理测试收不到日志。** [同步测试](https://github.com/2667598938/yanshi/blob/82329decb6ee7ae238042fa256ab4f87926cc8eb/server/app/tests/test_sse_session_sync_fixes.py#L156)单跑通过。先跑迁移时，删除 7 条操作和 6 条变更的断言仍通过，但 `caplog.text` 为空，缺少 `pruned`。若测试通过 `alembic.ini` 初始化配置，[迁移环境](https://github.com/2667598938/yanshi/blob/82329decb6ee7ae238042fa256ab4f87926cc8eb/server/alembic/env.py#L12)会在当前进程加载日志设置。复核中 `yanshi.sync.disabled` 变为真。

在 [#230 的 82329dec](https://github.com/2667598938/yanshi/commit/82329decb6ee7ae238042fa256ab4f87926cc8eb) 临时副本中使用 Python 3.12、锁定依赖和临时 SQLite。三个文件共四处加载配置。

| 测试文件 | 位置与影响 |
| --- | --- |
| [迁移一致性](https://github.com/2667598938/yanshi/blob/82329decb6ee7ae238042fa256ab4f87926cc8eb/server/app/tests/test_migration_consistency.py#L18) | 第 18、84 行各一次。只改这里，原先两份文件合跑的 8 项通过，但完整套件仍失败 |
| [AI 网关](https://github.com/2667598938/yanshi/blob/82329decb6ee7ae238042fa256ab4f87926cc8eb/server/app/tests/test_ai_platform_gateway.py#L942) | 会话和密钥迁移测试也会重设日志 |
| [部署配置](https://github.com/2667598938/yanshi/blob/82329decb6ee7ae238042fa256ab4f87926cc8eb/server/app/tests/test_config_deploy_hardening.py#L186) | 两条坏数据迁移测试共用一个初始化函数 |

在 `server/` 内分别启动新进程。第二条命令把五条迁移测试和六条同步相关测试放在同一进程，执行顺序不能拆开。

```bash
python -m pytest -q app/tests/test_sse_session_sync_fixes.py::test_sync_log_prune_and_full_resync_signal
python -m pytest -q \
  app/tests/test_ai_platform_gateway.py::test_migration_keeps_existing_conversations_and_encrypted_keys \
  app/tests/test_config_deploy_hardening.py::test_migration_survives_bad_json_bodies \
  app/tests/test_config_deploy_hardening.py::test_migration_dedupes_duplicate_school_keys \
  app/tests/test_migration_consistency.py \
  app/tests/test_sse_session_sync_fixes.py
python -m pytest -q
```

| 隔离副本 | 11 项按序回放 | 完整后端测试 |
| --- | --- | --- |
| 原始 #230 | 10 通过，1 失败 | [原 CI](https://github.com/2667598938/yanshi/runs/148869880498) 649 通过，1 失败，1 跳过 |
| 只隔离迁移一致性文件中的两处配置 | 10 通过，1 失败 | 649 通过，1 失败，1 跳过 |
| 隔离三个文件中的全部四处配置 | 11 通过 | 650 通过，1 跳过 |

对照仅将四处传入 `alembic.ini` 的初始化换为 `Config()`，保留各处的 `script_location`、临时数据库地址和全部断言。逐项对比了 326 个服务端文件，只有上表三份测试文件变化。正式修复仍需在业务候选上提交并复验，保留日志、清理计数、水位、旧游标全量重拉和正常增量行为。
