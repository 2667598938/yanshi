# 错题多图与断网录入复验

2026-12-29 · REV-D01 手工图片录入 · T15、T16

- 直父 [#318](https://github.com/2667598938/yanshi/pull/318) 的提交为 `2c7ef65f2d1d7dd8f9ca1f68797f4d78ea2386aa`。
- 本次代码提交为 `bd8ae62a72cefbb9d80ec8a6908d74945193bbb8`。从仓库根目录运行 `sha256sum --check docs/specification-baseline/evidence/20261229-mistake-photo-entry/SHA256SUMS.txt` 可核对列出的文件。
- 前端原先仅支持纯文字、可选 AI 截图识别和已有图片管理。最初在旧编辑页运行更新后的两份表单测试，10 项失败、23 项通过。另对失效编辑链接和编辑期间原题已删做了失败对照。对照包含文案和控件断言，不按独立故障数计。

## 本次实际执行

使用构建产物、FastAPI、独立浏览器上下文和临时账号。图片为本地生成的不同宽度 PNG。浏览器限制请求到回环地址，未启用真实 AI 或云对象存储。

| 步骤 | 检查到的结果 |
| --- | --- |
| T15 在 390 像素触屏视口进入错题本和编辑页后断网，录入“图片同步测试002”、真题标签、思路与解析。选两张题图，再向解析框派发含图片的粘贴事件 | 保存后本机可读，服务端没有错题。先看到宽 101、112 的题图，展开后才出现思路、解析和宽 123 的解析图。页面宽度未超过视口 |
| 恢复联网，读回数据库并用相同账号在 1280 像素的新会话打开 | 一条记录、两个题图键和一个解析图键。三个键各不相同，图片按原序解码，标签和两段说明保留 |
| T16 在第二个会话编辑正文，移除第一张题图，增加宽 134 的题图，第三个独立会话在 375 像素视口回读 | 仍是一条记录。题图宽 112、134，保留的题图键和解析图键不变。其他账号读取包括移除图在内的四个附件均为 404 |
| 向拍照文件输入框提供宽 145 的测试图片，不写文字直接保存 | 服务端新增一条仅含题图的错题，另一会话刷新后缩略图宽 145 |
| 组件与存储测试 | 覆盖分组排序、部分坏图、张数及体积限制、伪装类型、像素预算、处理期间切换账号、写入失败后重试和跨窗口删改保护 |

## 复跑方法

使用项目锁定依赖，另准备 pytest、Playwright、可执行的 Chromium 和已激活的 Python 环境。下列命令从仓库根目录执行，按实际安装位置设置 `CHROMIUM`。

```sh
export COMMERCE_ONLINE_ENABLED=false LITELLM_LOCAL_MODEL_COST_MAP=True
(
  cd web
  npm run build
  node_modules/.bin/vitest run tests/{mistake*,p2-*,attachments,backup,restore,sync*,room-session-switch,onboarding-view}.test.js --maxWorkers=3
  npm test -- --maxWorkers=4
  AI_ADMIN_BROWSER=1 AI_ADMIN_CHROMIUM="$CHROMIUM" AI_ADMIN_PYTHON="$(command -v python)" node_modules/.bin/vitest run tests/ai-admin-browser.test.js
)
(
  cd server
  ruff check app/tests/mistake_images_browser_check.py
  MISTAKE_CHROMIUM="$CHROMIUM" python -m pytest -q app/tests/test_attachment.py app/tests/mistake_images_browser_check.py --tb=short
)
```

- Node 24.24.0，前端专项 19 个文件、122 项通过。构建通过。全量 Node 5 项、Vitest 1022 项通过，默认跳过的 1 项管理端浏览器用例已单独开启并通过。专项与全量有重叠。模拟 DOM 环境仍有本机 3000 端口连接失败日志，构建仍有动态导入提示。
- SQLite 临时数据库与 Chromium 158 的上述后端命令共 8 项通过，含 1 项错题浏览器流程。Ruff 通过。FastAPI 依赖有一条弃用警告。
- 另在本地 PostgreSQL 17.12 临时回环实例运行相同的浏览器流程 1 次并通过。先在隔离库执行 Alembic 至 `b87ed13f6c02`，从模板复制测试库，用相同的临时账号和附件目录配置以及迁移校验代替 SQLite 建表。本次使用本地 TCP 适配，以上默认命令只复跑 SQLite，未执行 Docker 或生产验证。

## 保留边界

手动录入不调用 AI。每组最多 9 张，支持 JPG、PNG、WebP，单张输入及处理后均不超过 5 MB。客户端检查格式与像素预算，在白底画布重绘为最长边 2048 像素的 JPEG，联网后由原附件通道再次校验。移除操作只解除本题引用，不直接删除可能复用的附件。

测试覆盖已加载页面内断网保存和重连，未验证全新浏览器离线冷启动。粘贴事件与相机输入使用测试数据，真实系统剪贴板、手机相机、实体多设备及长时弱网仍待复测。该记录只覆盖本次变更，不能替代独立审计、完整错题域验收或上线验收。
