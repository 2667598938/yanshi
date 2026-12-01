# F3-G 规范验证与实际反例
远程基线83d0587636eb7e22866eeac67c9df06369513daa。执行两层检查，严格区分结构检查、标准Schema实例验证、运行验收。

## 远程全分卷静态检查（实际执行）
7份OpenAPI、统一事件、补充事件和实时Schema解析；258个HTTP操作，2825次本地引用遍历。未发现悬空引用、重复operationId、重复规范化method+path、同路径变量形状异名、重复参数、缺失路径必填参数、未声明security scheme、缺失response description或必填属性定义错误；80事件判别类型唯一，33实时帧；39工具引用的operationId存在。该自定义检查不是官方OpenAPI文档meta-schema验证，不证明语义和授权。

递归追踪Registered占位发现5项标记为proposed-not-implemented的接口：profile.preference.update、exam.admission.simulate、operations.config.draft、operations.studio.draft（嵌套props）、operations.ai.provider_draft。建议标记blocked-pending-registered-schema，发布门拒绝，不以标签本身作为运行时安全控制。最初直接引用扫描只发现4项，递归检查发现Studio嵌套第5项，已更正。material.favorite.add要求空JSON对象是协议易用性问题；回调原字节不是空JSON问题，不据误报修改回调。

## 正式 JSON Schema 实例验证（实际执行，抽样）
7份从远程提取的请求Schema（本地引用展开后手工转录，非整份OpenAPI）使用Python jsonschema Draft202012Validator.check_schema及FormatChecker。23个输入用例：14符合预期，9个Schema仍接受需拒绝或额外核定的语义。详细输入/结果见contracts/schema-samples.source.json和schema-sample-results.json。不是运行漏洞复现；业务守卫若实现可能拒绝。本轮未获得实际服务器或完整OpenAPI专用验证器，不把抽样当全量通过。

候选整改：非空凭证；协议版本唯一且必须由服务端对照当前必签集合（不存在必签协议时空集合如何处理待F0）；答案payload按题型判别互斥，未知题型拒绝，显式未答应允许单独结构，choice key/blank key必须归当前题目；路由枚举与模型选择互斥/依赖；注册键、版本及实际schema动态匹配后才允许写。字符串pattern与format校验只是结构层；例如UUID格式正确不等于归属正确，日期/时区/DST需业务核验，精确整数还需数据库范围限制。

## 正式完整验收准入（尚未运行）
固定OpenAPI 3.1.1和JSON Schema 2020-12候选，不仅因新版存在而升级。完整原始7分卷需在本地/CI用固定版本的OAS 3.1验证器及对应dialect schema，所有组件、引用、实例、格式、HTTP安全、路由合并及兼容性纳入；再执行全接口正反例、RBAC+ABAC对象越权、撤权竞态、幂等、SSE/WS和离线恢复、真实支付及数据库并发。运行测试not_run。无业务代码、DDL、实际迁移、真实支付。
参考标准：https://spec.openapis.org/oas/v3.1.1.html；https://json-schema.org/draft/2020-12/；https://json-schema.org/draft/2020-12/json-schema-validation 。
