# ROOM-06 用隔离 PostgreSQL 的实际迁移结构复测房间授权、在线人数和设备接管

[草稿 #312](https://github.com/2667598938/yanshi/pull/312) 基于 [#311](https://github.com/2667598938/yanshi/pull/311)。依据 [一起学规范](../../spec/43-r0-11-social-rooms.md) 的 SOC-D03、SOC-D04、SOC-D05。

| 核验项 | 引用 |
|---|---|
| 规范 main | `89aee4c75d0fcfc61aec987359e27d28b3112d67` |
| 代码父提交 | `60a9106b3fc7e0a2e000d444d3e3e8477b724189` |
| 代码候选 | `dac8a8f1b537af8a47284f7f8a687ecd8f857029` |
| 独立目录回读的 Git 树 | `4f4a39caef990e3d542cb17a5ed0477b097569ee` |

## 可重复运行的验证

在 [server 的常用命令](../../../../server/README.md#隔离-postgresql-房间回归) 中记录了三种入口。Linux、Python 3.12、Docker，PostgreSQL 17.12 镜像固定摘要，禁用容器网络。临时 Unix 套接字连接合成数据。先迁移空库，再为每个接口用例创建独立数据库副本，逐例核对 PostgreSQL 方言、实际数据库名称与当前 Alembic head。禁用 ORM 自动建表，原有 SQLite 路径保持独立。

在 server 目录激活虚拟环境后运行。浏览器专项还需要 Playwright 和预先构建的 web/dist。

```bash
bash scripts/check_postgres_room_migration.sh --tb=short
bash scripts/check_postgres_room_migration.sh --runtime --tb=short
ROOM_CHROMIUM=/usr/bin/chromium bash scripts/check_postgres_room_migration.sh --browser -s --tb=short
```

## 发现及修复

- 扩展到 69 项后，首次有 1 项失败。历史迁移 `f9b1d3e5a7c9` 预先创建了旧小组，原测试再插入相同主键。现在优先使用原记录，仅在空表时补齐。仍然核对新账号无默认成员资格，添加模拟旧组关系后仍无权查看他人的学习数据。
- 多份数据库副本增加了关库时间。旧版脚本限时 10 秒，曾留下测试套接字。现延长到 90 秒，移除容器后仅清理当前临时目录里的 PostgreSQL 套接字与锁文件。
- 观察端使用真实时间，用户断网时保留成员资格，90 秒失联窗口后停止计入在线人数。轮询导致页面切换状态略晚于服务端超时。恢复后重新显示在线，主动离开才显示离线。

## 验证结果

| 本地范围 | 核验记录 |
|---|---|
| PostgreSQL 迁移 | 106 条成员记录升级、回退和再升级逐项一致，未恢复旧授权或旧设备位置 |
| PostgreSQL 运行时 | 69 项通过，最终一轮使用 pytest-xdist 两个进程，临时实例无外网，逐例独立副本 |
| SQLite 及夹具检查 | 112 项通过，含 6 个无效套接字参数和 1 个未通过服务器身份检查的模拟场景 |
| 浏览器 | Chromium 两个合成账号、三个独立上下文，390、1024 和 1280 像素。断网后约 94.68 秒显示待确认，重连、接管、刷新、离开及人数核对通过 |
| 其他 | AI 管理浏览器用例使用本地模拟网关单独通过。5 个 Python 文件的 Ruff 格式与检查、Bash 语法和 28 项队列工具测试通过 |

### 对照验收清单

- T25、T26、T29、T30 核对公开和私密房间、邀请码、申请复核、踢出及旧码失效。
- T27、T28 核对离线、暂离和待确认的区别，短时隐私和跨设备接管不会补计共学时间。
- T31、T32 核对留言与目标、分周期排行、退出及房间解散后的失权。其他用例覆盖最后一个席位竞争、房间类型转换、百人查询次数和管理员人数去重。

以上为自动化覆盖，未将整条人工验收标成完成。各轮测试有重叠。Python 依赖仍有弃用提示。物理设备系统休眠、长时间弱网、真实音视频、独立审计及父级集成验证另行进行。未合并或发布。
