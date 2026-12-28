# 腾讯 TokenHub 免费权益：公开规则已核，账号权益未核

2026-12-28 对 Owner 提供端点使用现有研时安全出口读取目录成功，174 项。没有调用生成，推理 Bearer Key 只用于已授权目录读取，没有作为腾讯云 API 3.0 凭据使用。

已读取的腾讯官方依据：

- [新人免费体验包](https://cloud.tencent.com/document/product/1823/130053)：当前活动截至 2026-12-31，语言模型宣传体验量为 100 万 Tokens、有效期一年。免费优先；耗尽后，未开启后付费则停止，开启后付费则可能继续计费。实际支持、领取和余量以账号记录为准。
- [开通管理](https://cloud.tencent.com/document/product/1823/137795)：按模型查看领取状态、剩余量、有效期和按量付费开关；并非每个模型都支持免费体验。
- [在线推理](https://cloud.tencent.com/document/product/1823/130087)：默认服务可用体验包，自定义服务独立计费。
- [API 使用说明](https://cloud.tencent.com/document/product/1823/130078)：GET /v1/models 读取目录及模型状态，不能证明账户免费权限。
- [DescribeEndpoint](https://cloud.tencent.com/document/product/1823/134034)：非生成查询接口，Version=2026-03-22，域名 tokenhub.tencentcloudapi.com；可查询计费信息、免费额度和 API 地址。示例包含 PaymentEnabled、ChargeType 及 ChargeDetail.FreeQuota 的总量、已用量、比例、到期时间。EndpointId 可由 DescribeEndpointList 取得。
- 该接口使用[腾讯云 API 3.0 鉴权](https://cloud.tencent.com/document/api/1823/132283)，当前推理 Bearer Key 不能直接替代。DescribeModelQuota 是 TPM/RPM 限流额度，不能作为免费余额证据。

当前环境没有已绑定腾讯云只读身份，也没有目标模型的账号级免费余量、到期时间和后付费关闭记录，因此继续禁止腾讯生成。需要已有授权云身份的安全绑定或账号控制台权益记录；不要求在聊天、仓库或命令行粘贴密钥。公开活动规则不能替代账号证明。
