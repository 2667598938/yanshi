# 错题图片断网重试与配额复验

直父 a579d1f3c4f717912bc54e34f332ca4fab6c5b66，代码 dd45c3c8b89a7031eeb84fad179614d7ee6339b2。

使用合成附件和账号，锁定依赖、本机存储和独立数据库。迁移验证在空的临时 SQLite、PostgreSQL 17.12 库各运行一次。切勿在业务数据库运行降级。环境变量 DATABASE_URL 只指向每次新建的空库。浏览器及 PostgreSQL 接口复验使用已迁移至 c63de28a91f4 的隔离测试模板，YANSHI_TEST_ROOM_SOCKET 指向其私有 socket 目录。

```bash
(cd web && npm run build && node_modules/.bin/vitest run tests/{attachments,*image*,mistake*,sync*,clock*,offline*,backup,restore}.test.js --maxWorkers=2 --testTimeout=30000)
cd server
export COMMERCE_ONLINE_ENABLED=false LITELLM_LOCAL_MODEL_COST_MAP=True MISTAKE_CHROMIUM=/usr/bin/chromium
python -m alembic upgrade b87ed13f6c02
python -m alembic upgrade head
python -m alembic downgrade b87ed13f6c02
python -m alembic upgrade head
python -m alembic current
python -m alembic check
env -u YANSHI_TEST_ROOM_SOCKET python -m pytest -q app/tests/test_attachment.py --tb=short
python -m pytest -q app/tests/mistake_images_browser_check.py app/tests/test_attachment.py --tb=short
```

- 直父上 1 项前端和 3 项后端回归失败。并发传入同位置、同内容得到不同对象键，配额已满时无法取回丢失的回执。修复后按上传账号、同一道题的题图或解析图位置及原始字节区分重试。未发送位置的旧客户端保留独立上传行为。替换文件及删除后重传生成新键。
- 两种数据库都完成升级、降级、再升级，Alembic 结构检查均无新差异。构建、前端 19 文件 146 项、Prettier 和 Ruff 通过。SQLite 与 PostgreSQL 各 11 项接口检查通过。首次测试误把项目校验错误预期为 422，按统一处理器实际约定改验 400 和 40001，补验不回显字段值及存储写入、删除失败两项分支。
- Chromium 与 PostgreSQL 联调 1 项通过。服务端存完第一张图后丢弃回执，回到前台触发补传，核对首图复用了原键。服务端只有两张题图与一张解析图的三条记录。另端修改、换图、仅图收录及其他账号拒绝访问通过。
- 拆分执行，未触及真实云存储、付费服务或生产。覆盖成功提交后回执丢失，未模拟对象存储已落盘而数据库进程在提交前崩溃。真机与独立审计另验。
