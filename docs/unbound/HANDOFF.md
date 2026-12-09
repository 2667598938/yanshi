# Unbound 串行交接

当前执行者 `codex-current`，工作目录 `/workspace/yanshi`。开工时远端默认分支及本次规范基线 `4bb15f9aff7abf229f6b4b6b22a38c05c81e0188`。下次执行先刷新默认分支、检查三个工作树及各 PR 实际 HEAD、CI 和独立审计。研发分支叠加交付，均遵守合并及生产发布门禁。交接前再次读取远端 main 为 `7ae87bf8f441af204c165747eb2949201ea27a4f`，它比开工基线领先一项帮助反馈搜索分页提交。GitHub 对比未发现与本轮源码修改重叠的路径。新基线的干净浅克隆位于 `/workspace/scratch/yanshi-upstream`，下一任务须核对该主线后继续。

| 任务 | 研发分支与已回读候选 | 验收记录 |
| --- | --- | --- |
| UB-01 | `feat/unbound-brand-motion` · `90183845343f0a7ecfd3c7cfc1210440c6767a29` · [PR #206](https://github.com/2667598938/yanshi/pull/206) | Chromium 品牌和真实登录，7 个视口深浅主题。GitHub CI `48225976034` 通过。原三项独立复验通过；遮罩点击的最终候选已自测，仍待独立回读。 |
| UB-02 | `feat/unbound-focus-objects` · `ade9d44384a4124c4c07bb9e64f8bfe81cf9d100` · [PR #207](https://github.com/2667598938/yanshi/pull/207) | 六物件可见，Chromium 覆盖沙漏位移与冻结、番茄自然结算、隔离同步。焦点、对比度与跨路由复盘已整改，最后同会话单次提交自测通过，仍待独立回读。 |
| UB-03A | `feat/unbound-study-space` · `86c3cc7df67b9815ea90bf3863f58178df500bf7` · [PR #208](https://github.com/2667598938/yanshi/pull/208) | 双空间及考研首页流程 Chromium 通过，定向 91 项通过。考公仅为未开放的入口展示。 |
| UB-04A | `feat/unbound-statistics-motion` · 实现提交 `7565102b9fe7052e350514739d57070f2f41e372` | 统计真实数据、趋势过渡、图例和键盘运行通过；证据在 `evidence/statistics/`，独立审计待办。 [PR #209](https://github.com/2667598938/yanshi/pull/209) |

组合工作树格式检查和生产构建通过，前端 756 通过、1 跳过。

## 继续执行

- 核对 UB-03B 正式认证 13 项渠道清单。仅按真实能力开放操作，完成关闭态、品牌标志、加载错误、账号安全及能力联调。推进全局搜索、通知、工作区转场与迷你计时器。
- 以既有任务和日历数据推进 UB-04B，包括任务详情编辑、键盘等价操作、拖放、重排和统计其余状态。继续 [学习、AI、商业化与后台计划](README.md)。
- 回归 GitHub #202/#203：现有 SSE 就绪、已有草稿发布和关闭详情后补读，核验现有报道与最新代码差异。后台和运营数据必须用隔离验证。
- Motion Studio、资产级覆盖矩阵、管理员工作台、真实移动 Safari/Android、业务独立审计、全链路异常与资源性能验收尚未完成。进度状态以切片证据与候选 SHA 为准。

## 本地恢复

隔离项目在 `/workspace/yanshi`；品牌与专注的只读复验服务各自使用 `/workspace/yanshi-brand-review` 和 `/workspace/yanshi-focus-review`。主浏览器预览端口 3000，隔离后端 8301，范围为工作区内隔离 SQLite。启动与复验用到的临时文件在 `/workspace/scratch/unbound-runtime`；本机凭据文件仅供隔离测试，制品只保留不含凭据的摘要、截图和跑测脚本。迁移、运行脚本和数据库随本机环境存续，生产发布另履行仓库部署流程。

本轮环境中缺少五个前序候选包。ZIP 原码、测试和画面无法继承；后续如获得附件，按已确认设计核对真实差异。涉及授权校园素材、第三方验证、真实商户、AI 有费用的功能、生产及独立验收时，继续逐项应用现有合同和门禁。
