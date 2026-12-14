# 文档导航

从要做的事进入。当前实现查主线代码，产品决策查正式规范，验收结论查对应提交的测试与审计记录。

| 我要做什么 | 首先打开 | 需要核对 |
| --- | --- | --- |
| 在本机启动项目 | [安装与启动](development/local.md) | [前端](../web/README.md) · [后端](../server/README.md) · [CI 实际命令](../.github/workflows/ci.yml) |
| 选择下一项工作 | [开发导航](development/README.md) · [开发顺序](development/next.md) | [缺陷回放](development/regression-2026-12-12.md) · [提交约定](../CONTRIBUTING.md) |
| 整合在途分支 | [累计修复接入检查](development/recovery-2026-12-12.md) · [原始盘点](development/inventory-2026-12-12.md) | [全站与 AI 集成检查](development/integration-2026-12-12.md) · [设计与验收资料](history/unbound.md) |
| 接手十段审阅分支 | [前五段](development/review-2026-12-13.md) · [退款、人工券与专注](development/review-followup-2026-12-13.md) · [游客记录与窄屏](development/review-guest-mobile-2026-12-13.md) | [差异复查](development/verify-inventory.md) · [依赖审计](development/dependency-audit-2026-12-13.md) |
| 修改业务 | [代码入口](development/modules.md) | [产品规则](product/README.md) · [功能验收清单](acceptance-checklist.md) |
| 查产品决策与合同 | [工程索引](specification-baseline/ENGINEERING-INDEX.md) | [决策记录](specification-baseline/spec/16-decision-log.md) · [交付矩阵](specification-baseline/management/DELIVERY-CROSSWALK.md) |
| 接手任务或复核 | [开发入口](../AGENTS.md) | [单执行者协议](specification-baseline/COLLABORATION-PROTOCOL.md#当前协作模式) · [领取合同](specification-baseline/management/NEXT-TASK.md) · [交接记录](specification-baseline/management/HANDOFF-REGISTER.json) |
| 处理订单、公告、客服 | [运营手册目录](operations/README.md) | [后台入口与职责](operations/admin-development-operations-handbook.md) · [交易与客服](operations/commerce-support-operation.md) · [人工交易](operations/manual-commerce-operation.md) |
| 准备发布 | [阿里云 ECS 手册](../deploy/aliyun/README.md) | [发布检查清单快照](operations/release-readiness-2026-12-09.md) · [构建工作流](../.github/workflows/release-azure.yml) |
| 找回旧资料 | [历史资料目录](history/README.md) | [归档与研究交接](history/research.md) · [原件链接对照](history/source-links.md) · [架构决策](adr/README.md) |

## 文件放在哪里

- 日常开发路径、排查步骤与按日期生成的盘点放在 `development/`。保留日期和对应提交，过期结论不作为当前进度。
- 产品规则说明放在 `product/`，后台操作与运行说明放在 `operations/`，已结束的改版和复查记录放在 `history/`。新文档从所属目录索引链接。
- `specification-baseline/` 内的决策、合同、原件、测试证据与交接记录沿用各自的路径与校验方式。历史交付包内的相对链接按原件索引查找。
- 保留根层的[统一验收](acceptance-checklist.md)、[实现状态历史](implementation-status.md)、[改造规则](upgrade-53-61.md)、[房间共享](room-sharing-2026-10-29.md)和[席位规则](room-seats-rules.md)供既有引用使用。

整理文档后，在仓库根目录执行 `python tools/check_docs.py`。检查范围见[提交约定](../CONTRIBUTING.md)。
