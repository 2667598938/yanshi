# 应用与数据边界

[应用工厂](../../server/app/main.py)负责配置、生命周期、鉴权依赖和路由注册。保留 `/api/v1`、`/api/v1/v3` 和 `/health` 系列接口。管理端隐藏菜单之外，服务端还需独立验证管理员身份。AI 请求经过网关和额度检查。

浏览器按账号隔离 Dexie 数据库。学习记录、本地待发送项和版本信息在同一事务更新，联网后经 `/sync/commands` 和 `/sync/records` 同步。切换账号时先暂停旧队列，忽略迟到的响应。数据库存 UTC，学习日按 UTC+8 计算。

[模型注册](../../server/app/models/__init__.py)集中维护。正式迁移使用 [Alembic](../../server/alembic/env.py)，保留既有版本和 FTS 过滤。隔离身份验收工程 [R1](../../rebuild/r1-01a/INTEGRATION.md) 的独立 SQL 和合同不参与生产迁移。

[技术决策](../adr/README.md) · [原设计资料](../history/README.md)
