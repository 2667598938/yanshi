# 客服工单附件浏览器验收（2026-12-09）

真实本地 Chromium 流程：

1. 管理员创建测试会员。
2. 用户登录 `/support`，选择“支付/订单”，填写标题与描述。
3. 通过文件选择上传一张 320×240 JPEG 付款截图，前端显示待提交缩略图。
4. 提交工单后进入详情，`attachments` 缩略图按鉴权 Blob 加载，`naturalWidth=320`、`naturalHeight=240`。
5. 管理员登录 `/admin/support`，打开同一工单，后台同样加载该缩略图。

## 结果

- `run.json`：用户端 1 张待提交缩略图、详情 1 张 320×240；后台 1 张 320×240；`passed=true`。
- 截图 01：用户工单详情附件；截图 02：后台工单详情附件。
- `proof.jpg` 为脚本运行时生成的测试图，不纳入版本库。

## 复现

```bash
cd docs/specification-baseline/evidence/20261209-support-attachments-browser
YANSHI_ADMIN_PASSWORD=Admin2028 python smoke.py
```

依赖本地后端 `127.0.0.1:8000`、前端 `127.0.0.1:27341` 与 Chromium `/usr/local/bin/chromium`。管理员账号 `browser-admin@test.com`，普通测试密码 `Friend2028`。

本证据只证明附件上传和鉴权展示，不证明真实支付或退款；真实微信/支付宝仍未联调。
