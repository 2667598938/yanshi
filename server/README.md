# 研时后端

Python 3.12、FastAPI、SQLAlchemy 和 Alembic。应用入口为 [app/main.py](app/main.py)。开发环境的交互式接口文档位于 [localhost:8000/docs](http://127.0.0.1:8000/docs)。

## 从路由定位代码

| 位置 | 职责 |
| --- | --- |
| [app/modules](app/modules) | 按业务划分 `routes`、`services` 和 `schemas`，仅在需要时添加对应目录 |
| [app/infra/services](app/infra/services) | 附件、存储、备份、外部访问、就绪检查和写入保护 |
| [app/models](app/models) | ORM 模型与统一注册，供应用和迁移环境加载 |
| [app/deps.py](app/deps.py) · [app/errors.py](app/errors.py) | 身份、权限和数据库依赖，业务错误与响应格式 |
| [alembic/versions](alembic/versions) | 正式迁移历史，追加新版本并校验单头 |
| [app/tests](app/tests) · [scripts](scripts) | 隔离测试、冒烟、备份、恢复及迁移检查 |

学习接口由 [v3.py](app/modules/study/routes/v3.py) 按原公开顺序注册。管理接口在 [admin.py](app/modules/admin/routes/admin.py) 统一应用 `get_admin`。当子路由依赖父路由的鉴权时，只通过父路由挂载。其他后台接口在所属业务内核验权限。详见[模块地图](../docs/development/modules.md)和[架构说明](../docs/architecture/server.md)。

## 启动与验证

参照[本地环境](../docs/development/local.md)安装哈希锁定的依赖、创建开发库和初始化账号。在 `server/` 下激活虚拟环境后，可在隔离库中验证迁移和测试。

```bash
export DATABASE_URL=sqlite:///./reorg-check.sqlite
python -m alembic heads
python -m alembic upgrade head
python -m alembic check
python -m pytest -q
```

开发服务使用 `python -m uvicorn app.main:app --reload --host 127.0.0.1 --port 8000`。Windows 可使用 [init-db.bat](init-db.bat) 和 [start-dev.bat](start-dev.bat)。部署、备份和恢复见[运行手册](../docs/operations/README.md)。
