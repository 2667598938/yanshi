# Yanshi（研时）F5 统一验收与实施准入评审包
基线：d2b0e3e82aefa3021343df44633313b65f79fe3f；F3八轮及F4四轮已入库。本包仅本地候选研究，不授权GitHub写入、正式业务代码、实际DDL/迁移或真实服务启用。

## 六项交付
- [555项统一验收矩阵](spec/187-f5-unified-acceptance-matrix.md)：`contracts/f5-atomic-acceptance-matrix.candidate.json` 及同名 TSV（UTF-8 BOM，支持表格软件导入）。
- [114项工程不变量](spec/188-f5-engineering-invariant-specs.md)：逐项fixture、动作、断言、证据。
- [首批切片准入](spec/189-f5-slice-admission.md)：20组切片依赖、39项额外跨阶段启用边界、R1-00八项隔离底座检查。
- [实施与迁移规划](spec/190-f5-implementation-and-migration-plan.md)：沿用原R1–R6阶段，不提前真实收款及外部调用。
- [24项F4缺口整改](spec/191-f5-f4-remediation.md)：逐项保留原审计状态及复测条件；18条合成主链作回归来源。
- [11类冻结阻断及阶段评审](spec/192-f5-release-gates-and-review.md)：区分实施合同准入和生产发布门。

## 核验
13份源快照原始字节与远程树blob摘要一致（其中包含现行操作ID清单，不是七卷完整原件）；另读取7份现行工程规范的相关章节。555项原子原文/编号/分类及页面候选完整保留。实际独立结构检查与10个Schema拒绝负例通过，未执行真实业务测试。所有555项真实验收not_run，11类阻断仍open。参见 `contracts/f5-independent-validation.results.json`、`contracts/f5-remote-source-verification.results.json`。

复验方式：解压后，在本包根目录运行 `python validation/verify_f5.py`（需Python 3.10+及jsonschema）。此脚本只读取本地规范文件，不运行真实业务或网络请求。远程blob对照来自本轮读取固定提交的文件树，离线脚本重算本地摘要并与该记录比对。

## 下一步
评审本包后，建议单独授权R1-00隔离工程底座建设：不涉及正式业务和生产迁移，不批量生成未验证OpenAPI客户端。R1-01身份及后续切片需独立合同批准和实施授权。F5入库另需推送授权。
