# 附件写入进程中断与恢复复验

直父 b50e7e5f8c4580307561f8512a2dbeb88f8c6337，代码 c7da1222220fb9a7c5c9351e5f4ee5e01f00b622。

使用锁定依赖、合成账号、临时目录和隔离数据库。PostgreSQL 17.12 使用迁移至 d2b619a4ef83 的测试模板，导出 YANSHI_TEST_ROOM_SOCKET 指向该实例的私有 socket 目录。未设置该变量时 pytest 使用临时 SQLite。先构建 web/dist。

```bash
(cd web && npm run build)
cd server
export COMMERCE_ONLINE_ENABLED=false LITELLM_LOCAL_MODEL_COST_MAP=True MISTAKE_CHROMIUM=/usr/bin/chromium
cases=(app/tests/test_attachment_recovery.py app/tests/test_attachment.py app/tests/test_security_review_20261030.py::test_repeated_upload_delete_cannot_bypass_physical_disk_quota)
env -u YANSHI_TEST_ROOM_SOCKET python -m pytest -q "${cases[@]}" --tb=short
python -m pytest -q "${cases[@]}" app/tests/mistake_images_browser_check.py --tb=short
```

迁移仅在两个新建的可丢弃空库分别执行。为每次复验设置对应的 DATABASE_URL，切勿指向业务库。

```bash
python -m alembic upgrade c63de28a91f4
python -m alembic upgrade head
python -m alembic downgrade c63de28a91f4
python -m alembic upgrade head
python -m alembic check
```

## 故障与恢复边界

- 在直父上，隔离子进程完成本地文件保存，路由提交前直接退出。父进程能看到文件，数据库无附件、配额占用为零，也没有可供维护任务使用的写入登记。
- 新代码在保存前单独提交随机对象键、存储类别、位置摘要与重试时间。重新取得账号锁并复核配额与回执，正式附件和移除登记在同一事务提交。未提交的附件不可查看，不构成成功回执。
- 本地磁盘直接使用项目存储适配器。七牛路径通过 ImageStorage 调用模拟的 S3 客户端，PUT、读取和删除落在隔离目录。进程在保存成功、路由提交前以 73 退出。重新建立连接后，检查旧对象无法访问，原请求重试两次只计一份配额。推进到可清理时间，模拟删除失败，再次恢复后只有新图片可见且目录中只剩这一份。
- 维护任务只锁定已到期的登记，默认等待 24 小时。失败后隔一小时重试，存储位置不匹配时保留登记。即使错误登记命中了正式附件，也只移除登记。测试还覆盖了写入失败、最终事务提交失败、删除成功后清理事务失败、重复清理、正常引用保护和旧客户端独立上传。
- 两种数据库均完成升级、回退和再升级，Alembic 检查通过。未完成的写入须先对账，在线降级保护另在 SQLite 验证。未连接真实七牛服务，未模拟真实服务端延迟落盘、物理断电或多机存储切换。本机制用于有登记的新写入，不会扫描或猜测历史无登记文件的归属。独立审计仍待执行。
- 最终 SQLite 17 项、PostgreSQL 环境 18 项通过，其中保护降级的专项在两轮均使用独立临时 SQLite。PostgreSQL 环境额外包含 Chromium 丢失回执及跨端读取。Ruff 通过。FastAPI 与 Alembic 有既有弃用提示。
