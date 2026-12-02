# Yanshi R1-01A 开发交接包（规范，不含业务代码）
用户明确将实际编码交给豆包。本包含上一轮原始17文件ZIP（字节不变）、字段级数据库候选、任务清单、豆包指令及B/R1-02准备。A00-08的局部例外仅本地合成A实施；A00-05/A00-08整体不通过，不远程写入、不部署、不生产迁移。

- `DOUBAO-开发总指令.md`：复制给豆包的执行入口。
- `database-design.md` / `contracts/database-field-contract.candidate.json`：22个具体候选表、246处字段；补充物理化选择DB-A01–05，待实施PR审阅，不是已执行DDL。
- `contracts/development-worklist.json`：5个阶段，10项操作，48项原始运行验收。
- `contracts/R1-01B-research.candidate.json`：8个后置操作候选及安全边界；不授权开发。
- `contracts/R1-02-preparation.json`：49项原始需求工作包；未冻结全部接口。
- `original-R1-01A-admission.zip`：原始合同、Schema、测试规格及来源索引。

本轮不编写任何业务代码、SQL迁移脚本，不运行数据库或真实CI，不修改GitHub。结构审计不能证明业务安全。具体生产依赖、保留期限、真实渠道、Owner MFA及B/C能力仍未启用。
