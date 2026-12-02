# Yanshi F4-03 Owner 后台设计评审包
基于F4-01的50个Owner稳定页面及15工作区、F4-02深青设计语言。仅本地合成原型，不推送GitHub。

- `prototype/f4-03-owner-preview.html`：自包含离线原型，浏览器打开即可选择50页，顶部可切换异常情景。设备/页面预览嵌入F4-02原始HTML；无需联网。所有输入与结果为本地内存模拟，不使用真实账号/数据/支付/模型/通知；刷新不保证恢复草稿。
- `spec/181-f4-03-owner-page-design.md`：50项逐页设计规范。
- `spec/182-f4-03-owner-generation-prompts.md`：50份独立AI界面生成提示词。
- `spec/183-f4-03-validation-and-cross-end-handoff.md`：实际测试边界、已知不足、18条优先跨端链路。
- `contracts/owner-page-design.candidate.json`：原页面ID、路径、状态和阻断，增加逐页设计。
- `contracts/f4-04-cross-end-handoff.candidate.json`：50页候选关联及18条优先流程；均not_run。
- `contracts/atomic-page-handoff.source.json` 与 `f4-direct-scenarios.source.json`：F4-01原始追踪资料逐字保留，不代表控件级已验收。
- `contracts/browser-validation.results.json`：实际Chromium 250次页面检查与15条代表性交互测试；均通过。`prototype/*.png` 为六张实际截图。
- `prototype/user-preview-source.html`：F4-02原用户端HTML的逐字复制，独立可打开；Owner原型内嵌同源内容。
- `validation/test_owner_preview.py`：复现浏览器测试的辅助脚本，依赖Python Playwright及Chromium，非业务代码。

## 已知边界
50页面可浏览，不等于50页所有操作已完成。22种渲染类别复用部分布局。Studio草稿属性尚未绑定用户渲染器，部分低频操作仅模拟草稿/详情，未实际完成真实表单语义、跨端数据联动或无障碍验收；不接入真实服务。F4-04继续116页统一走查及18条优先跨端链路，33个直接F4场景；F5运行验收独立，11类F3阻断保留。
