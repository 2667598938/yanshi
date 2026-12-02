# Yanshi R1-01A 本地实施合同评审包
当前状态：研时专属参数已获用户批准；工程实现合同候选待最终实施授权。没有编写业务代码或进行远程写入。源索引为本轮读取的固定提交/文件blob记录，不是所有原始规范的本地复制。

- spec/01-implementation-contract.md：十项操作、五项接口缺口、证明/密码/会话/事务规则。
- contracts/ten-operation-contracts.candidate.json：十操作独立JSON Schema及54处既有字段语义追踪（不是完整OAS）。
- contracts/approved-parameters.json：本轮确认参数；候选KDF及其他运行边界仍需验收。
- contracts/data-authority.candidate.json 与 transaction-lock-plan.candidate.json：数据合同、局部锁图，未生成或执行DDL。
- contracts/runtime-acceptance.candidate.json：48条真实业务专项测试规格，全部not_run。
- spec/02-parallel-roadmap.md 与 contracts/parallel-preparation.json：B八操作研究准备、R1-02 49条原子需求准备清单。
- spec/03-admission-report.md 与 contracts/admission-gates.json：治理阻断及明确的开工条件。
- validation/verify_contract.py：仅验证本地Schema及结构、覆盖与局部DAG，不运行真实业务。

使用Python 3.10+及jsonschema执行 `python validation/verify_contract.py`。具体实际结果见 evidence/validation.results.json。完整性由manifest.json记录。
