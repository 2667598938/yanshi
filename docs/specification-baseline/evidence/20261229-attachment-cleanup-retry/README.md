# REV-T06 附件清理失败后继续处理同批对象

关联 [#328](https://github.com/2667598938/yanshi/issues/328)，接续 [#330](https://github.com/2667598938/yanshi/pull/330) 的写入中断恢复。规范 main `89aee4c75d0fcfc61aec987359e27d28b3112d67`，代码直父 [#334](https://github.com/2667598938/yanshi/pull/334) 为 `87b6d331e617af3c25c5be6207c4c9ceee6cc58f`。本次修复提交为 `21d81cde8f4b06052c2f69de8363ba256174ee35`。

## 场景

同一时刻有两条过期的写入登记，按对象键排序先处理模拟七牛对象，再处理本地文件。原先只有删除请求本身的错误会进入重试路径。初始化客户端失败或关闭客户端时出错会中断本轮维护，后面的本地文件得不到处理。

在修复前用相同的参数化测试单独运行 SQLite，2 项失败，1 项通过。修复将创建客户端、删除和关闭放在同一异常处理范围，沿用原来的错误类型和一小时后重试规则。新增用例如下。

| 故障注入 | 修复前 | 修复后本轮结束时 |
|---|---|---|
| 模拟客户端创建时抛出 InvalidRegionError | 整批中断 | 云对象及其登记保留，本地对象完成清理 |
| 删除请求抛出 EndpointConnectionError | 本地清理成功 | 同前，失败的云对象仍可重试 |
| 云对象已删除，关闭客户端抛出 RuntimeError | 整批中断 | 本地对象完成清理，保留云端登记以便确认 |

三个场景均验证恢复后的第一次重试只处理一条，下一次返回零，两条登记和测试文件均清除。关闭报错场景会再次删除已经不存在的对象，用于核对幂等性。未修改上传、配额算法、数据表或维护周期。

## 复验

Python 3.12.14，临时 SQLite 和隔离 PostgreSQL 17.12。PostgreSQL 测试模板已迁移到 `d2b619a4ef83`，`YANSHI_TEST_ROOM_SOCKET` 指向私有测试目录。以下命令使用仓库后端虚拟环境。

```bash
cd server
export COMMERCE_ONLINE_ENABLED=false LITELLM_LOCAL_MODEL_COST_MAP=True
ruff check app/services/image_storage.py app/tests/test_attachment_recovery.py
ruff format --check app/services/image_storage.py app/tests/test_attachment_recovery.py
cases=(app/tests/test_attachment_recovery.py app/tests/test_attachment.py app/tests/test_security_review_20261030.py::test_repeated_upload_delete_cannot_bypass_physical_disk_quota)
env -u YANSHI_TEST_ROOM_SOCKET python -m pytest -q "${cases[@]}" --tb=short
python -m pytest -q "${cases[@]}" --tb=short
```

Ruff 检查和格式校验通过。SQLite、PostgreSQL 各通过 20 项，覆盖三种新增故障、进程中断、事务回滚、重复清理、已引用图片保护、旧客户端与配额核算。

本地文件使用临时目录，七牛路径用模拟 S3 客户端及合成对象。未连接实际云存储，未读取或清理用户文件。实际服务、独立审计、集成 CI 和生产环境仍待验证。
