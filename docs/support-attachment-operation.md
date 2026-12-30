# 客服工单附件：上传、鉴权与展示

## 能力范围

客服工单支持最多 9 张图片附件。用户提交工单时上传截图，服务端把附件 key 解析为附件 ID 并写入工单；用户端和后台工单详情都通过带登录态的 Blob 请求展示缩略图，不暴露公开图片地址。

当前支持工单首条描述和双方回复中的图片，不支持文件与视频。图片上传复用现有附件服务：统一转 JPEG、计入上传者存储配额、保留宽高与字节数。

## 用户操作

1. `/support` 选择问题分类，填写标题和描述。
2. 点“添加截图”，可一次选择多张；前端逐张调用 `POST /api/v1/attachments/image?biz=proof`。
3. 提交时传 `attachment_keys`（字符串 key 数组），也可继续传旧的 `attachment_ids`；两者合计去重后最多 9 个。
4. 工单详情展示首条附件和每条回复的附件缩略图；删除待提交附件调用 `DELETE /api/v1/attachments?key=...`。
5. 回复区支持“添加回复图片”，用户和客服都可以附图；内部备注的附图只有管理员可见。

## 服务端校验

- key 必须属于当前登录用户且附件未删除；任一 key 不属于本人返回 403。
- 旧 `attachment_ids` 仍校验归属，兼容历史客户端。
- 工单和回复创建后只存附件 ID，不信任客户端传入的 URL 或文件信息。
- 工单首条与回复附件 key 都纳入附件回收的“已引用”集合，普通空间清理不会把仍在工单中的截图当孤儿删除。
- 查看图片走 `GET /api/v1/attachments/view?key=...`：上传者本人、管理员可看；客服回复给某工单的图片，该工单提交者也可看；其他人返回 404。

## 接口

- `POST /api/v1/attachments/image?biz=proof`，multipart `file`，返回 `{key, biz_type, width, height, size}`。
- `POST /api/v1/support/tickets`，body 增加 `attachment_keys: string[]`。
- `POST /api/v1/support/tickets/{ticket_no}/messages` 与后台回复接口同样接受 `attachment_keys`，并可带 `internal`。
- 工单详情返回 `attachments: [{id, key, url, content_type, width, height, size}]`；每条 `messages[]` 也带 `attachments`；`attachment_ids` 保留。
- 后台工单详情复用同一返回结构，管理员鉴权后可看图。

## 前端

- `web/src/views/SupportView.vue`：上传、预览、移除、提交；详情只读展示。
- `web/src/views/AdminSupportView.vue`：后台详情和回复附图。
- `web/src/components/ProofAttachmentUploader.vue`：上传、预览、移除、最多 9 张。
- 图片统一用 `BlobImage` 带 Authorization 拉取，避免把受保护截图变成公开静态资源。

## 限制与后续

- 图片仍可能包含聊天记录、订单号、手机号等敏感信息；客服应只在工单处理范围内使用，不得外传。
- 没有 OCR、自动打码、病毒扫描和内容审核；如后续开放文件类型，需要单独做类型白名单与安全扫描。
- 回复附件只允许图片；内部备注图片不会返回给用户。
- 工单关闭后不能继续回复或追加附件；需要重新建单。

## 个人图片回收

在「数据与关于 → 图片空间与回收」查看本次可回收数量和预计空间。先同步其他设备，尤其要核对尚未提交的图片。已提交工单、订单和其他有效业务引用仍受服务端保护。

新版前端用 `GET /api/v1/attachments/storage?include_candidates=true` 读取当前账号的候选图片，排除本机错题、离线队列、冲突、在途命令和 AI 草稿仍使用的图片。确认后再次核对本机引用，向 `POST /api/v1/attachments/reclaim-selected` 只提交本次可回收的对象键数组，每次最多 500 项。服务端加锁后复核归属、时限和业务引用。实际回收量可能更少。

- 退出页面、关闭面板、切换会话后，未提交的确认失效。已提交的操作可能已经完成，重新打开可查看当前用量。
- 其他设备尚未同步的引用，以及本机最后一次检查之后写入的草稿无法由服务端判断。旧客户端仍按原接口回收，不具备本机清单保护。先升级服务端再更新客户端。新客户端遇到缺少清单的旧服务端时将提示重试。
