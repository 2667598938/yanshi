# 客服工单附件：上传、鉴权与展示

## 能力范围

客服工单支持最多 9 张图片附件。用户提交工单时上传截图，服务端把附件 key 解析为附件 ID 并写入工单；用户端和后台工单详情都通过带登录态的 Blob 请求展示缩略图，不暴露公开图片地址。

当前只支持图片，不支持文件、视频和工单回复中的附件。图片上传复用现有附件服务：统一转 JPEG、计入用户存储配额、保留宽高与字节数。

## 用户操作

1. `/support` 选择问题分类，填写标题和描述。
2. 点“添加截图”，可一次选择多张；前端逐张调用 `POST /api/v1/attachments/image?biz=proof`。
3. 提交时传 `attachment_keys`（字符串 key 数组），也可继续传旧的 `attachment_ids`；两者合计去重后最多 9 个。
4. 工单详情展示附件缩略图；删除待提交附件调用 `DELETE /api/v1/attachments?key=...`。

## 服务端校验

- key 必须属于当前登录用户且附件未删除；任一 key 不属于本人返回 403。
- 旧 `attachment_ids` 仍校验归属，兼容历史客户端。
- 工单创建后只存附件 ID，不信任客户端传入的 URL 或文件信息。
- 工单附件 key 纳入附件回收的“已引用”集合，普通空间清理不会把仍在工单中的截图当孤儿删除。
- 查看图片走 `GET /api/v1/attachments/view?key=...`：上传者本人和管理员可看，其他人返回 404。

## 接口

- `POST /api/v1/attachments/image?biz=proof`，multipart `file`，返回 `{key, biz_type, width, height, size}`。
- `POST /api/v1/support/tickets`，body 增加 `attachment_keys: string[]`。
- 工单详情返回 `attachments: [{id, key, url, content_type, width, height, size}]`；`attachment_ids` 保留。
- 后台工单详情复用同一返回结构，管理员鉴权后可看图。

## 前端

- `web/src/views/SupportView.vue`：上传、预览、移除、提交；详情只读展示。
- `web/src/views/AdminSupportView.vue`：后台详情只读展示。
- 图片统一用 `BlobImage` 带 Authorization 拉取，避免把受保护截图变成公开静态资源。

## 限制与后续

- 图片仍可能包含聊天记录、订单号、手机号等敏感信息；客服应只在工单处理范围内使用，不得外传。
- 没有 OCR、自动打码、病毒扫描和内容审核；如后续开放文件类型，需要单独做类型白名单与安全扫描。
- 工单回复暂不支持追加附件；如需“客服回传凭证”，应扩展 `SupportMessage` 附件字段并单独迁移。
