# 后台与运营手册

[返回文档导航](../README.md) · [定位代码](../development/modules.md) · [阿里云部署与恢复](../../deploy/aliyun/README.md)

先查[后台开发与运营手册](admin-development-operations-handbook.md)，从 16 个后台页面定位操作说明、服务端代码和待验权限。按业务查阅时使用以下分类。

## 交易与权益

| 任务 | 说明 |
| --- | --- |
| 查会员、Token、订单、履约和退款 | [交易和客服总览](commerce-support-operation.md) |
| 设置运营联系方式、核对人工收款 | [人工交易](manual-commerce-operation.md) |
| 查在线渠道配置和开关 | [支付适配器](payment-operation.md) |
| 查活动资格、奖励和发券 | [营销活动](marketing-operation.md) |
| 查折扣计算、锁券、核销、取消返券 | [优惠券结算](coupon-settlement-operation.md) · [旧券兼容问题 #234](https://github.com/2667598938/yanshi/issues/234) |

## 触达与展示

- [运营驾驶舱](cockpit-operation.md) · [用户分群](user-segments-operation.md)
- [定向公告及站内消息](notice-operation.md) · [实时推送与补读](realtime-events-operation.md)
- [网站装修版本与回滚](site-appearance-operation.md)

## 帮助与客服

- [帮助中心](help-center-operation.md) · [文章反馈处理](help-feedback-operation.md)
- [工单分配](support-assignment-operation.md) · [图片附件](support-attachment-operation.md) · [满意度评价](support-rating-operation.md)
- [首次响应与解决时长](support-response-operation.md) · [客服上下班与 SLA](support-worktime-sla.md)

## 音视频与发布

- [25 人 SFU 运行条件](sfu-room-operation.md)
- [2026-12-09 发布检查清单](release-readiness-2026-12-09.md)记录当日进度。发布前按[实际部署手册](../../deploy/aliyun/README.md)核实镜像摘要、备份和回滚条件。

人工确认收款和在线支付使用不同的验证流程。在线收款默认关闭，商户授权、真实回调和对账须另行验证。
