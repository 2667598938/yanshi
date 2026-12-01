# F3 API合同总纲 v2.7
输入 7dd96322b72e2a3fd338e2e09f591da7932d9c44。F2 ENG-D07–12批准，累计12工程方向、154产品决策。以下均Proposed；不是已上线或最终冻结接口。OpenAPI 3.1.1候选，JSON Schema 2020-12，RFC9457错误，WHATWG SSE；选择3.1.1为兼容候选，非声称最新。
| 分卷 | HTTP操作 | 共享Schema |
|---|---:|---:|
| [contracts/openapi-core.json](../contracts/openapi-core.json) | 57 | 25 |
| [contracts/openapi-learning.json](../contracts/openapi-learning.json) | 52 | 26 |
| [contracts/openapi-ai.json](../contracts/openapi-ai.json) | 35 | 23 |
| [contracts/openapi-social.json](../contracts/openapi-social.json) | 29 | 9 |
| [contracts/openapi-owner.json](../contracts/openapi-owner.json) | 38 | 16 |
| [contracts/openapi-callbacks.json](../contracts/openapi-callbacks.json) | 1 | 0 |
合计212 HTTP操作（1渠道阻断占位），16内部合同；不等于所有功能逐原子需求已覆盖。
- /api/v1相对路径；用户、Owner、预认证、公开、渠道分开；内部命令不开放任意HTTP调用。历史09及专题路径是候选；/subscriptions/me统一订阅查询；/commerce/quotes商品报价、/ai/quotes AI报价、/refunds/quote退款试算；/owner/releases统一激活；房间join与position/enter不同。兼容别名须共用命令和幂等scope。
- JSON UTF-8；UUID、UTC RFC3339、DATE；BIGINT金额/Token/seq/revision及精确NUMERIC以十进制字符串，避免JS精度损失。未知nullable与省略分开。输入白名单，禁止客户端指定actor/owner/balance；DTO只显式投影，不序列化所有ORM字段。Registered.value未冻结占位；实际按schema_key/version验证，对应写入关闭。
- GET与确定性POST compare/query无收费副作用。命令专用动作、禁止通用表CRUD。200正常，202异步受理非完成；普通写回执+data，秘密流程专用响应。列表cursor绑定主体/过滤/快照/权限epoch；next_cursor=null终止，分页上限待核。CAS用expected_revision及409，不同时引入未定义If-Match语义；若采用ETag按RFC9110另核。协议兼容需审查可选字段/版本及安全未知状态。
参考：https://spec.openapis.org/oas/v3.1.1.html；https://www.rfc-editor.org/rfc/rfc9457.html；https://www.rfc-editor.org/rfc/rfc9110.html；https://html.spec.whatwg.org/multipage/server-sent-events.html。未验证真实供应商协议。