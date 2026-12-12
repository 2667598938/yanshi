# 下一步开发

**先修旧券结算和跨标签数据问题，再集成 AI，最后分批接入全站改版。** 这是基于 [2026-12-12 主线盘点](inventory-2026-12-12.md)的建议顺序。接手时先复查 [开放问题](https://github.com/2667598938/yanshi/issues) 和 [候选 PR](https://github.com/2667598938/yanshi/pulls)，已修复的场景只补缺失证据。

[开发导航](README.md) · [代码入口](modules.md) · [本地启动](local.md) · [协作合同](../specification-baseline/management/NEXT-TASK.md) · [提交要求](../../CONTRIBUTING.md)

复现步骤见[订单、登录和本地数据回放](regression-2026-12-12.md)。整合前先看[迁移分叉与冲突清单](integration-2026-12-12.md)。#230 和 #231 各自只有一个迁移头，直接放在一起会产生两个头。

## 1　先处理会影响订单或学习记录的缺陷

| 顺序 | 复现与修改位置 | 交付条件 |
| --- | --- | --- |
| 1A　[旧券结算 #234](https://github.com/2667598938/yanshi/issues/234) | 先补旧表单只有 days、units，缺少 percent_off 的回归。[报价服务](../../server/app/services/coupon.py)当前把空比例转成 0 并抛出 500。对照券列表、人工和在线下单共用校验，将无效历史券明确标为不可用并给运营处理入口。 | 无异常 500、无扣款或锁券副作用。19 元无券订单保持原价，明确减免 20% 时实付 15.20 元，取消后可再次使用。缺失比例不自动推断，补偿另行决策。 |
| 1B　[游客计时与迁移 #197](https://github.com/2667598938/yanshi/issues/197) | [旧数据迁移](../../web/src/db/index.js)在捕获写入异常后仍设置完成标记。验证事务失败与重复导入，再查[计时器](../../web/src/stores/timer.js)的暂停、保存和清理是否只修改持有的会话。 | 用两个同源标签验证旧 ID 无法覆盖新 ID，关页后可正常接管。首次写入失败不标完成，连续重启只导入一次，游客记录不进入本人同步队列。 |
| 1C　核清旧交接 | 定向复核[登录恢复](../../web/tests/auth-restore.test.js)、[错题迁移](../../web/tests/mistake-legacy-outbox-roundtrip.test.js)、后台人工订单。分别验证启动、后台刷新、切换账号。 | 限流或临时断网保留仍有效的身份，明确失效正常退出。旧错题中断后精准补入队列。订单 A 切 B 后刷新、前进、后退与筛选一致，无支付或账本变化。 |

第一张卡建议从 `origin/main` 创建 `fix/legacy-discount-coupon`，在 `server/` 使用隔离 SQLite 和合成账号运行 `python -m pytest -q app/tests/test_order_coupons.py app/tests/test_commerce.py app/tests/test_marketing.py`。在优惠券用例中补缺比例的旧券场景。保留失败证据、修复结果和升级前后金额对照。该卡不接通商户。

## 2　按同一个候选版本验证 AI

1. 以新主线为父提交，先接 [#232](https://github.com/2667598938/yanshi/pull/232) 的超时、流式心跳与额度预留，再接 [#231](https://github.com/2667598938/yanshi/pull/231) 的会话分支、历史引用与场景。依照[积压 PR 决策](../adr/0001-backlog-merge-policy.md)用独立集成分支交一个面向 main 的 PR。
2. 在 [ai_wallet.py](../../server/app/services/ai_wallet.py) 先限定可引用的历史，再按预算选择完整轮次。报价和执行使用相同上下文，保留当前问题全文，源消息删除后不得在分支继续使用。验证数据库升级、回退与既有历史读取。
3. 在 [AiView.vue](../../web/src/views/AiView.vue) 和[页面测试](../../web/tests/ai-view.test.js)同时保留分支草稿、模型可用状态、字符计数与停止重试。同步处理[设置页](../../web/src/views/SettingsCategoryView.vue)仍显示的个人密钥文案。普通用户只选择后台授权的模型。
4. 组合测试覆盖长中文及补充平面字符、慢响应、断流、取消、限流、重复请求、切换账号、分支删除、模型下架和预算不足。核对一次派发、一次结算、无残留预占，桌面和手机各跑一次。使用合成供应商先跑回归，真实渠道验收另记。

## 3　拆开改版与跨模块修复

- [#230](https://github.com/2667598938/yanshi/pull/230) 先复现日志测试失败，分别提取账号隔离与同步、交易与配置、页面动效三组变更。从新主线逐组核差，避免把已修过的 `coupon.py`、`db/index.js` 和 AI 文件回退。每组跑相关回归和完整 CI，再处理下一组。
- [#206–#228 的对照表](inventory-2026-12-12.md)用于找遗漏。主页、登录、专注、学习空间、日历、AI 与后台按实际路由验证，覆盖手机、桌面、浅深色、减少动效和断网恢复。完成证据对应后再决定哪些草稿可归档。
- [#233](https://github.com/2667598938/yanshi/pull/233) 的整理版见[后台手册](../operations/admin-development-operations-handbook.md)。拟议权限单独评审，避免将原稿再次放回 `docs/` 根层。

## 4　补产品场景与发布证据

- [#196](https://github.com/2667598938/yanshi/issues/196) 回放跳过考试日期、梦校目录暂缺与恢复、手工录分、三刷、401 条历史分页及失败重试。[#199](https://github.com/2667598938/yanshi/issues/199) 补房主发起、指定人确认、拒绝与取消，多端刷新保持一致。
- [#27](https://github.com/2667598938/yanshi/issues/27) 仍需独立身份验收。[#18](https://github.com/2667598938/yanshi/issues/18)、[#19](https://github.com/2667598938/yanshi/issues/19)、[#20](https://github.com/2667598938/yanshi/issues/20)、[#21](https://github.com/2667598938/yanshi/issues/21) 分别核对历史资产和研究交接，依照各自的授权与依赖处理。
- 发布前核对[主线工作流](../../.github/workflows/ci.yml)的迁移、后端、前端、容器与备份恢复结果。部署后比对 API 与 Web 摘要、HTTPS、真实邮件送达和所启用的外部服务。支付、第三方登录、LiveKit 各自保留未验项。
