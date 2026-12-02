# 97事件／144消费关系注册检查

| 分类 | 数量 |
| --- | --- |
| existing-key-candidate-not-verified | 136 |
| explicit-key-proposal-pending | 6 |
| fanout-unregistered | 2 |

已有具体key文本并非注册完成。ReleaseActivated、ReleaseRolledBack仍有未绑定fanout入口；必须以批准的不可变manifest解析已注册consumer，按release_id+manifest_hash+dependency_key+consumer_key唯一刷新。未知消费者阻断发布，不允许任意循环事件。其余缺key的6项仍仅候选（上轮已提出键）；不能将补充说明视为实际业务唯一性。

FocusFactRevised使用已存在的事实事件，ExamAnswerCandidateRecorded及Resolved仅对应候选。任何新增事件名称先登记Schema、生产者、消费者及版本，不从注释直接产生。所有真实消费者测试not_run。
