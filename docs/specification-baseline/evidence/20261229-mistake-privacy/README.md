# ROOM-02 私人错题与图片访问

2026-12-29，单执行者。依据 [SOC-D05 字段级授权](../../spec/44-r0-11-community-privacy.md)，同房关系不授予成员查看私人错题的权限。QA-23、QA-34 部分覆盖。位置、心跳、移出和隐私开关见 [ROOM-01](../20261229-room-privacy/README.md)。

- 规范 main `89aee4c75d0fcfc61aec987359e27d28b3112d67`
- 代码父提交 [#307](https://github.com/2667598938/yanshi/pull/307) `93828a2e6941c95bd8952aace77638e11c8b8afc`
- 当前分支 `integration/mistake-privacy-dec29`，[草稿 #308](https://github.com/2667598938/yanshi/pull/308) 候选 `b7e7caf5d5d57cb531def4300881637250fcf386`
- 候选树 `9a218df6ec66a955922d8cef2277285911ede378`，本地重算与远端一致，父子差异 18 个文件已回读。

## 复现与修复

原测试按 10 月旧规则假设共享后可读错题。对照 12 月已批准的最低共享原则更新断言，修复前验证普通成员的共享快照可包含错题，同房的管理员凭图片地址可取到文件。后端 2 项、前端 3 项新预期在修改前失败。

1. 房间快照按读取者过滤，分页前排除其他人的错题。增量跳过错题创建、修改和删除的编号，继续推进同步游标。本人同步、导出和附件读取保持不变。
2. 原图请求只允许上传者访问，其他成员和管理员均返回 404。关闭隐私模式不会额外开放错题。此处没有实现对象和版本级的主动分享。
3. 客户端兼容旧响应时不展示他人错题。读取、写入缓存时按服务端的 `mistake/<上传者编号>/<文件>` 格式排除其他账号的图片，打开账号数据库时按键清除该类旧缓存。清理以缓存可用为前提，权限判断独立执行。不能召回此前已下载的副本。
4. 入房确认、设置提示和公共说明候选同步更新。API 返回版本 `2026-12-29`。本次没有发布公告、批准协议或改变线上说明。

## 自测

- 后端 `python -m pytest -q app/tests/test_{group_v1,group_incremental,room_sharing,attachment,beta_end_to_end,preferences_contract}.py` 44 项通过，`python -m pytest -q app/tests/test_self_audit.py` 5 项通过。6 个 Python 文件通过 Ruff 检查与格式校验，FastAPI 遥测仍有依赖弃用警告。
- 前端 `node_modules/.bin/vitest run tests/{*image*,group*,*mistake*,*backup*,*account*,*attachment*,room-create-confirm,room-sharing-consent,room-admission-race,room-lifecycle,study-room-session}.test.js --maxWorkers=2 --testTimeout=18000`，24 文件 108 项通过。`npm run build` 通过。
- [#307](https://github.com/2667598938/yanshi/pull/307) 对应隔离副本的全量前端回归通过 Node 5 项和 Vitest 948 项，默认跳过 1 项 AI 管理浏览器测试。各批次覆盖有重合。

## T21、T23、T67、T69、T70

两套临时 FastAPI、SQLite 与本地图片目录，合成账号，独立 Chromium 会话，分别测试 1 张题图加 1 张解析图和 2 张题图加 1 张解析图。未使用真实用户数据，真实扣费关闭。

- 在 390 像素视口断网导入 v5 备份，导出核对图片内容，再删题和合并恢复。恢复联网后，首次未认证上传经会话恢复重试，最终云端仅一条记录，图片引用齐全。使用 1280 像素新会话查看解析，图片均解码成功。断开 API 再重载仍可查看本人缓存。
- 另一账号凭房间码加入，确认同处一个房间，读取普通列表、按类型筛选、按房间筛选和增量，均未返回错题或编号。作者读取每一张图片均返回 200 和 no-store，同房成员请求相同地址均为 404。
- 本次走已有备份恢复路径。旧 T15 的新建选图、真实移动设备、外部七牛存储和真实 AI 没有据此计为通过。现有任务、专注、历史和排行仍需要独立授权整改。等待准确候选的独立审计、集成与发布验收。


## 当前候选全量回归

隔离副本执行 `npm test -- --maxWorkers=3 --testTimeout=20000`，Node 5 项、Vitest 154 文件 950 项通过，退出码 0。测试环境有本机 3000 端口拒绝连接日志。默认跳过的 AI 管理浏览器用例另以 `AI_ADMIN_BROWSER=1`、本地模拟 TLS 网关及 Chromium 独立运行，1 项通过，未连接真实供应商。
