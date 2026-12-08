## 动机

<!-- 解决什么问题；关联 issue 用 "Closes #123" -->

## 改动面

<!-- 主要文件与行为变化；数据库/接口/配置变更单独列出 -->

## 验证

<!-- 贴命令与结果，例如 pytest 481 passed；不要只写“已测试” -->

- [ ] `ruff format --check . && ruff check .`
- [ ] `python3 -m pytest -q`
- [ ] `npm run format:check && npm run build`
- [ ] `npx vitest run`
- [ ] 涉及模型层：已附迁移并通过 `alembic check`
- [ ] 无密钥、`.env`、数据库文件、构建产物

## 风险与回滚

<!-- 灰度/回滚方式；无则写“无” -->
