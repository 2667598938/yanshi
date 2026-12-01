# F3 Schema候选整改与真实本地验证
源 68a8279803bf0ec964a56b7ce3ed35bf020d2706。保留原七卷不变；候选32接口单独OpenAPI 3.1.1。实际使用jsonschema 4.26.0 Draft202012Validator.check_schema与FormatChecker校验58份请求/响应data结构、7份修订原请求结构；执行173个新候选实例（正例、伪造actor/额外字段、缺必填），另8个专项实例，均与结构预期一致。没有运行研时服务、数据库、授权或业务测试。

重跑上轮23个实际样例：原14符合、9差距；候选后20符合、3仍需领域/注册校验。修复非空证明、重复协议、答案题型互斥与显式未答、未知route及model_required条件；route采用39中的auto/local_only/model_required。local_only禁止提供接入模型版本为候选限制，不覆盖既有已授权回退规则；真实模型可用性/资格仍需服务端检查。

| 残留样例 | 真实原因 |
|---|---|
| F3-SCHEMA-07 / identity.registration.confirm | 必签集合取当前权威版本；可能没有必签项，不能机械minItems=1 |
| F3-SCHEMA-21 / profile.preference.update | Registered必须按实际注册键/版本及域validator匹配；通用wrapper不能证明许可 |
| F3-SCHEMA-22 / operations.config.draft | Registered必须按实际注册键/版本及域validator匹配；通用wrapper不能证明许可 |

5项Registered占位接口拟显式blocked-pending-registered-schema，但仅候选元数据，不等于部署安全门。实际需绑定definition_id、schema_key、schema_version、scope及发布依赖，拒绝未知或不匹配、额外字段、缺真实权限。答案choice/blank key归属、blank_key逐键唯一、deadline和主写epoch、locator端点顺序/边界、复习间隔与房间容量均为语义验证，不能靠格式断言替代。未安装完整OpenAPI专用验证器，未取得全量官方元Schema验证环境；不声称全部OAS标准通过。标准参考：https://spec.openapis.org/oas/v3.1.1.html 与 https://json-schema.org/draft/2020-12/json-schema-validation 。
