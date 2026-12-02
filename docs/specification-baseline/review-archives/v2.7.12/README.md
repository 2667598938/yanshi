# Yanshi v2.7.12 本地研究增量

远程基线 `f19df568d04da287dcc69a6975970c342a8dfb3d`。用户确认v2.7.11方向，暂不授权推送。仅本地规范，不开发业务代码、DDL、实际迁移，不修改现行OpenAPI或Yanxu。

| 项目 | 实际结果 |
| --- | --- |
| version | 2.7.12 |
| source_commit | f19df568d04da287dcc69a6975970c342a8dfb3d |
| field_dispositions | 268 |
| field_status | {'blocked': 135, 'candidate': 133} |
| same_name_checked | 849 |
| same_name_semantic_remaining | 849 |
| remaining_historic_ambiguous_unregistered | 0 |
| domain_gap_candidates | 68 |
| F4_handoff | 33 |
| F5_handoff | 114 |
| direct_partial_support | 340 |
| events | 97 |
| relations | 144 |
| effect_classes | {'effect': 28, 'security': 3, 'notification': 17, 'projection': 89, 'reminder': 6, 'observation': 1} |
| models | 13 |
| priority_operations | 32 |
| tools | 62 |
| dedicated_services | 7 |
| config_definitions | 44 |
| entitlements | 18 |
| schemas_checked | 168 |
| schema_pass | 168 |
| schema_fixtures | 504 |
| schema_matches | 504 |
| semantic_fixtures | 21 |
| semantic_matches | 21 |
| oas_checks | [('openapi-callbacks.remote-evidence.json', 0), ('openapi-f3-priority.candidate.json', 0), ('openapi-f3-priority-v2.7.8.candidate.json', 0)] |
| exact_remote_oas_checked | 1 |
| freeze_blockers | 11 |
| remote_write | False |
| runtime_tests | not_run |

139–147规范及contracts为对应机器索引/候选合同/实际验证记录。所有新增领域及业务候选均not_run，F3未冻结；849同名字段仍待逐语义核定，660历史歧义完成登记而非全部解决。
