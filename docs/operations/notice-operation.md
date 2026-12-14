# 定向公告与站内消息运行说明

对应公告切片：公告草稿、目标人群、发布 fanout、站内消息送达、真实已读与撤回。后台入口 `/admin/notices`，用户入口为首页公告条与 `/messages` 消息中心。

## 1. 公告模型

`notices` 保存：

- 标题、正文、正文格式（纯文本/Markdown/HTML）、类型（系统、更新、维护、紧急、安全、营销、福利、客服、自定义）；
- 优先级 `0-1000`，数值越大越靠前；可置顶、可标记强提醒；
- 目标人群：`all`（全体）、`user`（指定用户 ID）、`vip`（有效会员/永久会员）、`new_user`（注册 7 天内）；
- 展示位置：`top | home | message | popup`，可多选；
- 图片 key、跳转链接、按钮文案；
- 开始/结束时间、状态 `draft | published | revoked`、版本、创建人、发布时间。

`messages` 新增可空 `notice_id` 外键，公告 fanout 写入的站内消息会保留关联，用于统计送达和真实已读。历史普通消息不受影响。

## 2. 发布流程

1. 管理员在 `/admin/notices` 新建并保存草稿。
2. 点击发布时，服务端按目标人群筛选启用中的普通用户；指定用户只按 `audience_value` 中的用户 ID 投递。
3. 每个目标用户写入一条 `kind=notice` 的站内 `Message`，`dedupe_key=notice:{notice_id}:{version}`，同一版本不重复写入。
4. 若设置了未来开始时间，发布不会提前 fanout；公告在开始时间后由 `/api/v1/notices/active` 提供给用户端，但不会补发历史站内消息。需要定时提醒时，应另建定时任务或改成立即发布。
5. 已发布公告不能直接编辑；需撤回后重新建版本。撤回只停止 active 展示，不删除已送达的历史消息。

## 3. 用户端

- `GET /api/v1/notices/active?placement=home|top|message|popup|all` 先筛选当前用户、有效时间及展位，再返回至多 30 条匹配公告。定向公告优先，同组按置顶、优先级、ID 倒序。每条附本人最新消息的 `message_id` 与 `is_read`，供弹窗上报已读。
- 首页 `NoticeBar` 读取 `home` 位置，展示首条公告；用户可临时隐藏，隐藏状态只存当前浏览器会话。
- 公告链接默认 `/messages`，也可配置站内路由或其他可访问外链。
- 消息中心展示 fanout 产生的站内消息（正文为去标签纯文本，避免截断 HTML），用户点开后可标记已读。

## 4. 统计口径

`GET /api/v1/admin/notices/{id}/stats`：

- `target_users`：按当前公告人群条件实时计算的目标用户数；
- `delivered_users`：`messages.notice_id` 关联的实际写入条数；
- `read_users`：上述消息中 `is_read=true` 的条数；
- `read_rate`：`read_users / delivered_users`，没有送达时为 0。

这些是站内送达与真实已读，不代表短信、邮件、微信模板消息或手机推送成功。首页公告条/消息中心已接入 SSE 实时事件与 60 秒轮询兜底；发布时仍不补发未来公告的历史消息，站内送达以 `messages.notice_id` 写入为准。

## 5. 边界

- 公告正文支持纯文本/Markdown/HTML；HTML 写入和读取都经白名单清洗，公告条/消息中心使用纯文本摘要，首页 popup 展示富文本。
- `force=true` 的 popup 公告由 `NoticePopup` 消费：不能关闭，只能查看详情；非 force 可“稍后再说”。
- popup 按“用户 + 公告 + 版本”写入 localStorage 防重复弹；关闭时上报站内消息已读，上报失败不阻断关闭。
- `popup` 只在登录用户且 `isLearner` 时挂载，不影响管理员后台。
- 公告发布没有短信/邮件渠道，也没有外部推送回执。
- 指定用户公告必须至少提供一个用户 ID；不存在的用户 ID 不会投递。
