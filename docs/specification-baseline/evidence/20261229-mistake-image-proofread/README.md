# 错题图片放大、截图核对与首轮兼容复验

直父 ad2e82b11e286d3ee72a987e48d10225576a5268，代码 35125fd39be83c2adfa32f7dba8234be6ebd1535。

使用项目锁定的依赖、Chromium、临时测试账号和 PostgreSQL 17.12 迁移库。先配置 YANSHI_TEST_ROOM_SOCKET 指向隔离测试模板的私有 socket 目录，使用安装了项目依赖、pytest 及 Playwright 的 Python。

```bash
export COMMERCE_ONLINE_ENABLED=false LITELLM_LOCAL_MODEL_COST_MAP=True MISTAKE_CHROMIUM=/usr/bin/chromium
(cd web && npm run build && npm test -- --maxWorkers=2 --testTimeout=30000 --hookTimeout=30000)
(cd web && node_modules/.bin/vitest run tests/{reactive-clock,mistake*,sync*,clock*,*image*,attachments,offline*,backup,restore}.test.js --maxWorkers=2 --testTimeout=30000)
(cd web && AI_ADMIN_BROWSER=1 AI_ADMIN_PYTHON="$PWD/../server/.venv/bin/python" AI_ADMIN_CHROMIUM=/usr/bin/chromium node_modules/.bin/vitest run tests/ai-admin-browser.test.js --maxWorkers=1)
(cd server && python -m pytest -q app/tests/mistake_proofread_browser_check.py app/tests/test_ai_vision_tools.py::test_mistake_capture_uses_only_the_owned_screenshot app/tests/mistake_review_browser_check.py --tb=short)
```

- 编辑器 38 项通过。核对截图时允许主动修正符号，原题干保持到用户确认时，原错因默认保留。仅勾选时采用建议错因。空白、恶意标签、重复选图、额度不足、账号切换及迟到回执均有测试。
- PostgreSQL 与 Chromium 浏览器、独立接口测试共 2 项通过。390 像素宽度的手工编辑器首次离线放大图片，图片内部可滚动且页面没有横向溢出。未启用视觉模型时，实际服务端旧接口保持 40920。仅在浏览器测试里模拟能力、临时上传、识别和清理响应，验证识别内容按文本显示，修改后确认填入、保留原错因、可选添加题目图。接口测试沿用仓库本地模型替身。
- 上述检查不涉及真实模型、个人截图、付费结算或生产网络。不代表已开放旧识别接口，不验证识别准确率。真机与独立审计待验。

## 复习时钟回归

- 初次全量检查 Node 5 项通过，Vitest 1060 项通过、1 项失败、1 项按开关跳过。开关项为管理员工作流，首次并行执行超过 85 秒，之后使用原脚本单独执行，1280 与 390 像素两种宽度均通过。
- reactive-clock 的原有断言暴露 #324 的兼容问题。旧记录有有效到期时间但缺少阶段字段时，恢复首轮语义，显式越界或非法阶段仍拒绝。保留旧历史，只在用户确认后写入新阶段。未修改原跨日测试。修复后构建通过，20 个前端文件 159 项通过，含原失败、旧数据、重复点击与无效阶段。
- 修复后 PostgreSQL 上的浏览器和接口共 3 项通过，覆盖截图核对、独立接口以及八轮复习重连回读。
