# 避免并发上传阻塞前一个请求的提交

[草稿 #341](https://github.com/2667598938/yanshi/pull/341) 接续 [#340](https://github.com/2667598938/yanshi/pull/340)。规范 main 为 `89aee4c75d0fcfc61aec987359e27d28b3112d67`，代码直父为 `cadb03ef2f333bc30d10a0f05cb0b0a65347cbb2`，修复提交为 `7f938af8c022675c2b3cf0f043379bd1a3e0d048`。

## 现象

在 #340 浏览器验收期间，纯图片错题上传超时。SQLite 日志显示限流计数在 `BEGIN IMMEDIATE` 等待数据库写锁。第一个上传持有写锁，正在工作线程中保存图片，需要回到事件循环提交。另一个请求在事件循环中同步等待写锁，使第一个请求无法及时提交。

## 复现与修复

用同一 ASGI 事件循环和两个真实上传请求，将第一个请求停在存储写入点。等第二个请求执行限流检查再放行。分别覆盖后续上传为图片或头像。父版本两项均在限流处报 SQLite 数据库被锁。仅在这两个测试中将 SQLite 等锁时间缩短到 1.5 秒。

图片和头像路由均改为同步函数，由 FastAPI 在工作线程中处理，图片转换、写入及最终提交不再来回等待事件循环。接口路径、上传上限、鉴权、存储计量、重试和回滚语义保持不变。适配直接调用内部保存函数的进程退出与提交失败测试。

## 开发验证

SQLite 与 PostgreSQL 配置各 21 项通过，包括两个交叠请求都成功、各有一条有效附件、没有残留写入意图，以及重复上传、故障回滚和中断清理。SQLite 配合 Chromium 的错题图片流程也通过，包含此前超时的纯图片上传及新窗口恢复 AI 草稿。两个配置均使用合成账号和隔离环境。对象存储使用本地或测试替身，未接触生产与真实云存储。开发自验完成，集成 CI 与独立审计仍待进行。

```bash
cd server
export COMMERCE_ONLINE_ENABLED=false LITELLM_LOCAL_MODEL_COST_MAP=True MISTAKE_CHROMIUM=/usr/bin/chromium
tests="app/tests/test_attachment.py app/tests/test_attachment_recovery.py"
.venv/bin/ruff check app/routers/attachments.py $tests
.venv/bin/ruff format --check app/routers/attachments.py $tests
env -u YANSHI_TEST_ROOM_SOCKET .venv/bin/python -m pytest -q $tests --tb=short
# 仅设置隔离的 PostgreSQL 测试套接字后执行
test -n "$YANSHI_TEST_ROOM_SOCKET" && .venv/bin/python -m pytest -q $tests --tb=short
# 前端已构建
env -u YANSHI_TEST_ROOM_SOCKET .venv/bin/python -m pytest -q app/tests/mistake_images_browser_check.py --tb=short
```
