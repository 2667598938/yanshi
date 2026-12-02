# Yanshi（研时）R1-00 隔离工程底座

**状态：本地技术探针已运行，R1-00整体准入仍阻断。**
远程基线：`6bcca995ad06fbd6ce70957b9f18da62e758d63f`（F5已入库）。本目录不是远程仓库克隆，不拥有该提交的Git祖先关系。本地独立分支 `rebuild/r1-00-foundation-local` 仅用于隔离测试；没有创建远程分支或推送本轮成果。所有数据为合成夹具，不包含正式业务功能、用户记录、生产迁移或真实服务凭据。

## 1. 实际证据

- `evidence/f5-push.results.json`：已核验的F5提交、树、变更范围及原件摘要证据。
- `evidence/local-validation.results.json`：独立临时Python虚拟环境中19/19个本地检查通过（含21个pytest测试、8个TypeScript运行样例；计数不相加）。
- `evidence/local-test.log`：实际本地测试命令、输出与退出码。
- `evidence/local-validation.initial-failure.json`、`local-test.initial-failure.log`：首次子venv未继承外层venv的依赖，保留失败证据；后续改为复制19个已观测版本的已安装发行包文件并通过复测。
- `evidence/environment-observation.json`：网络、缺失工具、OS网络namespace检查结果。
- `evidence/pg-probe.results.json`：缺少Docker，前置条件拒绝，退出2；没有运行数据库事务或备份恢复。
- `evidence/r1-00-admission.results.json`：A00-01–08逐门判定。不得将本地检查通过冒充整体准入。

## 2. 本地目录

| 路径 | 职责 |
|---|---|
| `foundation/backend/` | 仅ASGI健康探针、合成模式守卫、结构化日志与进程内socket限制 |
| `foundation/frontend/` | TypeScript严格类型及运行样例，无Vue业务页面 |
| `foundation/contracts/` | 观测版本、依赖关系、隔离策略和七卷正式OpenAPI Git摘要；禁止生成客户端 |
| `foundation/postgres/` | 候选Compose隔离环境、无业务含义的SQL夹具、真实PG并发/备份与Redis探针脚本 |
| `foundation/tests/` | 本地测试；未包含正式业务测试 |
| `foundation/scripts/` | 离线复制、测试执行及准入拒绝脚本 |
| `foundation/ci/` | CI候选检查合同；未部署GitHub Actions |

## 3. 复验已执行的本地探针

在Linux测试机、已安装与 `foundation/contracts/requirements-probe.lock` 相符的19个Python包，以及已观测版本的Node/TypeScript环境下，从解压后的包根目录运行：

```bash
python foundation/scripts/run_local.py
python foundation/scripts/check_admission.py
```

首条命令只执行本地探针，不下载依赖；创建无system-site-packages的临时venv，从现有安装复制已登记的发行包文件，并核对文件摘要及版本。测试后临时环境自动删除。未获得原始wheel及其发布方哈希，故此不是完整生产依赖锁或跨机器洁净安装证明。第二条命令当前预期退出2；整体工程准入仍阻断。网络策略只在测试进程内阻止特定Python socket审计事件，不是OS级网络沙箱。没有建立实际Vue构建产物。

## 4. 真实PostgreSQL/Redis探针的运行条件

当前容器无Docker/PostgreSQL/Redis服务且DNS失败。不要在生产服务器或正式数据库执行。仅在本地隔离开发机上使用经过独立审核、已预载的不可变镜像摘要；不得用未经核验的标签或虚构摘要。配置环境变量 `R1_PG_IMAGE`、`R1_REDIS_IMAGE` 为各自真实 `postgres@sha256:...`、`redis@sha256:...` 形式的批准摘要（这里的省略号不是可执行值）。探针不会自动拉取镜像，拒绝远程Docker endpoint，并且没有外部DSN参数。之后由获准执行者运行：

```bash
python foundation/postgres/run_pg_probe.py --execute
```

脚本将创建唯一的临时Compose project、无网络/无对外端口的容器和临时合成凭据，测试独立PG连接的行锁、`pg_blocking_pids`服务端证据、CAS、唯一键冲突、事务回滚、receipt/outbox原子性、失败注入及逻辑备份恢复，同时检查Redis PING/SET/GET。结束后仅清理本次生成的project及其临时卷。上述脚本目前仅语法/声明检查通过，真实Docker行为、SQL结果、备份恢复及镜像兼容性尚未实测；首跑须审查输出和实际清理。严禁改成生产数据库DSN执行。未采用SQLite替代PostgreSQL并发证据。

## 5. 下一步（不自动批准）

1. 完成真实仓库克隆及隔离分支祖先核验；另行授权后才可创建或推送远程分支。
2. 在获准的网络可用测试环境完成Vue、PG、Redis、对象存储及工具链的独立版本/许可/制品摘要审核，执行真实事务、隔离及恢复测试。
3. 依据实际结果配置候选CI，验证必需检查及审阅门，不向main自动合并。
4. R1-01身份切片仍需独立批准F0证据、最小认证方式、对象权限、模型及接口、锁序、合成安全用例；本轮不得实施登录、注册或正式数据库。

11类F3/F5阻断保持open，32候选接口不合并，62候选工具禁用；555项生产验收仍未运行。没有具体生产容量、时延、RPO/RTO或上线承诺。
