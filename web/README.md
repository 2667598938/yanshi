# 研时前端

Vue 3、Pinia、Dexie 和 Vite。学习端和后台共用一个应用。开发服务器使用 `27341` 端口，`/api` 转发到 `http://127.0.0.1:8000`。

从 `web/` 目录运行以下命令。安装依赖和启动后端的完整步骤见[本地环境](../docs/development/local.md)。

```bash
npm ci
npm run dev
npm test
npm run build
```

## 一次请求经过哪些文件

1. [入口](src/main.js)调用[启动流程](src/app/bootstrap.js)，恢复账号、选择本地库、安装路由后挂载 [App](src/app/App.vue)。
2. [路由表](src/app/router/index.js)指向 `src/features/<业务>/pages` 或 `src/admin/<业务>`。组件、状态、专属样式和接口跟随业务目录。跨业务通用界面与工具放在 [shared](src/shared)。
3. [接口索引](src/api/index.js)只转出业务实现。[HTTP 客户端](src/platform/http/client.js)处理鉴权、服务器响应和流式请求。独立身份验收使用 `src/api/identity.js`。
4. [本地库](src/platform/db/index.js)按账号隔离。[同步引擎](src/platform/sync/engine.js)处理待发送变更与冲突。用户切换时核对数据所属账号。学习日按 UTC+8 划分。

## 生成物与测试

- [测试目录](tests)覆盖 Node、Vitest 与浏览器夹具。业务与测试的对应关系见[模块地图](../docs/development/modules.md)。
- 离线演示来自[模板](scripts/neural-demo.template.html)与 [AI 样式](src/features/ai/styles/ai-neural.css)。启动、测试和构建前自动生成 `public/previews/ai-neural.html`，只提交源文件。
- [动效工作台](motion-studio.html)和独立身份验收页保留各自入口。生产构建结果位于 `dist/`。
