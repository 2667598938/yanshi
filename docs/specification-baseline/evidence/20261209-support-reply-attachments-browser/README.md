# 客服工单回复附件浏览器验收（2026-12-09）

真实本地 Chromium 流程：

1. 管理员创建测试会员，用户通过 API 建一张普通工单。
2. 用户打开工单详情，在回复区上传 300×220 JPEG 并发送“这是补充的付款截图。”；详情中该回复显示鉴权缩略图。
3. 管理员打开后台工单，看到用户回复图片；上传 260×200 JPEG 并发送“后台已收到，回传核对图。”。
4. 用户刷新工单，看到双方两条回复及两张图片（300×220、260×200）。

## 结果

- `run.json`：`user_reply_images` 1 张、`admin_reply_images` 2 张、`user_sees_both_images` 2 张，宽高均大于 0，`passed=true`。
- 截图 01：用户回复附图；截图 02：后台双图；截图 03：用户刷新后看到客服回图。
- 脚本中的两张 JPEG 为运行时生成，不纳入版本库。

## 复现

```bash
cd docs/specification-baseline/evidence/20261209-support-reply-attachments-browser
YANSHI_ADMIN_PASSWORD=Admin2028 python smoke.py
```

依赖本地后端 `127.0.0.1:8000`、前端 `127.0.0.1:27341` 与 Chromium `/usr/local/bin/chromium`。该证据只证明图片附件展示，不证明文件附件、OCR 或真实支付。
