# 错题本机草稿与跨窗口收录复验

2026-12-29 · REV-D01、REV-T03、REV-T06 的本机恢复部分、REV-T16。代码 `67b62801e8924a2b1de65e5cd8ba576f552c3c8e`，直父 [#321](https://github.com/2667598938/yanshi/pull/321) 的 `e8738d3adcbcc5ebff6d60b7cb3bf9e894f26ae5`。

登录用户手工新建错题时，文字与题图、解析图暂存在该账号的本机数据库。再次进入可以选择继续填写或另起新题。确认收录后在同一个事务内删除对应草稿、写入错题并加入同步队列。原题编辑和其他页面预填不会载入手工草稿。新题默认未分类，已归档的科目须重新选择。未确认的 AI 截图不会进草稿。

## 实测

- 旧编辑页上新增的五个恢复场景均失败。后续测试复现了连续切后台只恢复第一版的问题，改为等本机写锁后核对草稿版本。覆盖两窗口重复收录、按账号隔离、取消和确认丢弃、配额失败、损坏记录、收录回滚及归档科目。
- Node 24.22.3 构建通过，22 个文件共 147 项前端专项通过，含编辑页 32 项。Prettier、Ruff 通过。构建有动态导入提示，模拟环境有本地端口连接日志。
- Chromium 156，390 像素触屏视口断网录入两张题图、一张解析图和文字，退出重开，先看到空白表单，选择继续后两组图片、正文与解析均可恢复，服务端无该错题。收录后联网补传，桌面会话回读并修改，第三个会话核对顺序，另一账号不能读取附件。另验仅图收录。未调用真实 AI，全部使用临时账号和合成图片。
- 浏览器流程在临时 SQLite 通过，随后增加损坏记录防护并修正连续切后台写入，使用最终构建在迁移至 `b87ed13f6c02` 的 PostgreSQL 17.12 临时库通过。FastAPI 依赖有弃用警告。
- 尚未验证操作系统强制结束进程、物理手机、系统剪贴板、存储服务已收到附件但响应丢失时的去重或上线环境。自测不能替代独立审计。

## 复跑

从仓库根目录执行，使用锁定依赖与 Python 测试环境、项目 Pillow 回补、Playwright 和 Chromium。默认走临时 SQLite。PostgreSQL 用例需为项目隔离测试脚本的 Unix 套接字设置 YANSHI_TEST_ROOM_SOCKET，预先将模板库迁移至当前版本。

```bash
(
  cd web
  npm run build
  node_modules/.bin/vitest run tests/{mistake*,p2-*,attachments,backup,restore,sync*,room-session-switch,onboarding-view,startup-entry,focus-paused-reload}.test.js --maxWorkers=2 --testTimeout=30000
)
(
  cd server
  COMMERCE_ONLINE_ENABLED=false LITELLM_LOCAL_MODEL_COST_MAP=True MISTAKE_CHROMIUM="$(command -v chromium)" python -m pytest -q app/tests/mistake_images_browser_check.py --tb=short
)
```
