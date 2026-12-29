# 错题详情、选图和草稿的会话隔离

[草稿 #337](https://github.com/2667598938/yanshi/pull/337) 接续 [#336](https://github.com/2667598938/yanshi/pull/336)。规范 main 为 `89aee4c75d0fcfc61aec987359e27d28b3112d67`，代码直父为 `044dc4f698693a066186c4a19d4e8616b12c0c6c`，修复提交为 `8e789d3cfa12f87b1c5b0f562a0ba838a4f17baa`。

## 问题与验证

在同一个已挂载的错题页面使用两个合成账号。先在第一个账号输入搜索词，打开一道含题图和解析图的题，显示解析并选择图片。第二个账号使用相同本地题号和不同题文。另测账号编号不变、登录世代改变，以及退出时本地库尚未切换的情形。

| 动作 | 直父 | 修复后 |
|---|---|---|
| 切换账号或同账号重新登录后确认旧选图 | 旧题干、解析和图片写入当前会话的本地 AI 草稿 | 旧选图和搜索清空，不写草稿、不跳转，新题可以正常创建草稿 |
| 登录切换进行中 | 仍可看到旧题与解析 | 暂时隐藏错题内容 |
| 连续点击确认，写入期间换号 | 旧回执触发两次跳转 | 只发起一次写入，换号后不跳转 |
| 删除或复习等待中重新登录 | 新题操作仍被旧请求阻塞 | 新详情可操作，旧回执不关闭详情或提示成功 |

修复前以上 6 项测试均失败。修复后再补 1 项退出回归，连同错题、排期和同步共 14 文件 141 项通过。生产构建及新增测试格式检查通过。测试在 happy-dom、Pinia 与模拟 IndexedDB 上执行。未发送 AI 请求，未对真实账户进行操作。真实设备登录切换及独立复验另行核对。

```bash
cd web
npm run build
node_modules/.bin/prettier --check tests/mistake-book-session.test.js
node_modules/.bin/vitest run tests/mistake*.test.js tests/review-v3.test.js tests/sync.test.js --maxWorkers=2 --testTimeout=30000 --hookTimeout=30000
```
