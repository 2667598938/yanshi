# Yanshi v2.7.11 本地研究增量

远程基线 `f19df568d04da287dcc69a6975970c342a8dfb3d`；v2.7.8–10原包51项摘要核验。用户明确不授权推送；只新增本地规范，不修改业务、正式OpenAPI、DDL、迁移或Yanxu。

| 项目 | 实际结果 |
|---|---|
| version | 2.7.11 |
| source_commit | f19df568d04da287dcc69a6975970c342a8dfb3d |
| new_field_dispositions | 102 |
| field_counts | {'blocked': 40, 'candidate': 62} |
| remaining_old_ambiguous_unlocated | 268 |
| new_direct_atomic | 93 |
| total_direct_atomic | 340 |
| triage_counts | {'direct-partial-candidate': 93, 'domain-contract-gap-review': 68, 'F5-invariant-required': 114, 'F4-prototype-required': 33} |
| events | 97 |
| relations | 144 |
| generic_payload_events | 21 |
| tools | 62 |
| config_definitions | 44 |
| entitlements | 18 |
| model_groups | 13 |
| priority_operations | 32 |
| schemas_checked | 190 |
| schema_examples | 380 |
| schema_matches | 380 |
| semantic_examples | 13 |
| semantic_matches | 13 |
| sample_generation_blockers | 0 |
| oas_errors | [0, 0] |
| remote_write | False |
| runtime_tests | not_run |

131–138与contracts对应机器索引、候选DTO和实际验证记录。全部候选，业务验收not_run，F3未冻结。
