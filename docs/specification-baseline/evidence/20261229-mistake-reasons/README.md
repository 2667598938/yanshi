# 错因离线使用与历史名称复验

2026-12-29 · T17 · 直父 [#320](https://github.com/2667598938/yanshi/pull/320) 的提交为 `0ad0c5d183d2310916ea46d21db84adb10e3de4e`。本次代码为 `18a103c9e86e4ef50957b9b20de08451c129c6e5`。

错误类型管理与手工编辑页共用当前账号的 IndexedDB 缓存。只缓存类型编号和名称。已保存的错题按当时的名称展示。离线仍可选已有类型，联网且列表读取成功后才能新增、改名或删除。后端防止自定义项与预置编号或名称冲突。

## 检查结果

- 在旧实现上新增的 7 项前端测试全部失败。后端新增的名称冲突测试同样失败。
- 修改后前端专项 20 个文件、129 项通过，构建通过。后端临时 SQLite 测试 7 项通过，Ruff 和本批前端文件的 Prettier 检查通过。前端模拟环境仍有本地端口连接日志，FastAPI 依赖提示弃用。
- 使用 Chromium 158、390 像素视口、构建产物、回环服务和临时账号另做一次联调。在线创建“单位换算”，打开编辑页并返回列表，断网后重新进入编辑页选用该错因保存新错题。联网后将名称改为“量纲分析”，再次断网确认管理按钮禁用，联网后按钮恢复。重新进入错题本，历史条目仍显示旧名称，新题可以选用新名称。未收到页面异常。
- 组件测试另覆盖切换账号撤回确认框、忽略迟到的读写响应、重复回车、删改后缓存、首次离线时的预置项。服务端测试验证其他账号不能修改和删除本账号的类型，允许不同账号使用相同的自定义名称。

## 复验

使用项目依赖和隔离测试环境，以下命令在仓库根目录用 Bash 执行。

```bash
(
  cd web
  node_modules/.bin/vitest run tests/{mistake*,p2-*,attachments,backup,restore,sync*,room-session-switch,onboarding-view}.test.js --maxWorkers=3
  npm run build
)
(
  cd server
  ruff check app/routers/error_types.py app/tests/test_mistake_reasons.py
  COMMERCE_ONLINE_ENABLED=false LITELLM_LOCAL_MODEL_COST_MAP=True python -m pytest -q app/tests/test_account_ai.py app/tests/test_mistake_reasons.py --tb=short
)
```

以上为专项回归。浏览器流程按上文步骤单独复测，未执行全量前端、物理多设备、生产或独立审计。离线读取需要本机已载入相应页面并存在本账号缓存，未验证离线冷启动。
