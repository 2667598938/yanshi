# 172 阶段退出纠偏：F4隔离原型准入提案
用户问何时下一步。先前将F5实际并发/数据库/支付与F3全量冻结绑定，又将F3冻结当F4入口，造成循环。建议仅调整原型准入，绝非删除11类阻断或批准业务开发。F3不宣称冻结；F4与未闭合工程合同可并行，但不得产生真实业务事实。
## 建议的下一步（需用户确认）
1. 下一轮直接进入F4-01：全站信息架构、页面清单、用户端/Owner两端导航、设计系统和页面→原子需求映射；优先主链路原型。保留555稳定编号、33项F4、114项F5、68项领域缺口及340项部分接口候选。不可把目录数量当完成率。当前还剩399处同名候选，按对应页面和后续实施切片核定，不作为低/高保真原型的全局前置条件。
2. F4-02用户端：认证/引导、首页校园轮播、任务/日历、专注、错题/复习、模考/资料、统计、AI、共学、个人中心、会员钱包及订单；具体页面数量待注册表推导，保留主要入口与移动响应式、键盘、无障碍。每页设计正常/空/加载/错误/权限/离线/未知/付费及安全相关状态，不假装真实渠道可用。
3. F4-03 Owner：15工作区的经营、任务、异常、行动优先；Studio同渲染器候选、配置发布向导、商业与AI工作台、审批及真实回执、故障及数据权利。禁止把后台缩成通用CRUD。原型素材合规且合成，数据与真实服务隔离。
4. F4-04交互原型走查：页面流、状态图、权限、价格呈现、用户确认和可访问性；通过原型评审后，F5定义逐切片测试及实施准入。不承诺所有F3阻断已清。
## 阻断重新分级（均仍blocked）
| 阻断 | F4原型允许范围 | 硬阻断的实际阶段/能力 |
|---|---|---|
| B01 F0认证及归属 | F4 synthetic authentication flows; unknown rules explicit | identity implementation/launch |
| B02 原849同名字段语义 | F4 DTO placeholders; do not assert exact authoritative field until confirmed | affected API merge and slice implementation |
| B03 68领域缺口 | F4 map all 68 requirements to workflows with unresolved service state | affected domain implementation |
| B04 13组模型及32操作 | F4 show 32 candidate routes as mock only | F2/F3 merge and DB implementation |
| B05 97事件/144关系 | F4 render mock real-state distinctions | event registration and runtime launch |
| B06 62工具 | F4 AI simulated, all tools disabled | tool enablement and real egress |
| B07 44配置/18权益 | F4 mock prices/entitlements, no sale | real commercial launch |
| B08 全量OpenAPI | F4 no code generation from unvalidated OAS | formal F3 freeze/API generation |
| B09 实时/离线/数据权利 | F4 mock offline, unknown, revoked and recovery states | real sync/realtime/data-rights enablement |
| B10 F4/F5承接 | F4 create original 33 prototype requirements; F5 define 114 invariants; all 555 preserved | F4/F5 completion and slice release |
| B11 性能/迁移 | F4 no production data or performance promises | migration and real launch |
## 完成定义
F4入口：用户批准、页面及权威服务映射登记、合成数据隔离、所有未决状态显式；不是F3正式冻结。F4出口：注册页面均有完整交互与状态验收、33项直接承接明确、相关340/68项映射且差距公开，F5承接114项不变量及全555项运行验收。开发入口按独立垂直切片取得正式字段/接口/权限/事务及验收标准，用户另授权；上线需真实运行和合规。F3标准验证仍须完成，建议从完整仓库归档取得原件再验证，不每轮重复失败路径。无新授权不得远程写入。
