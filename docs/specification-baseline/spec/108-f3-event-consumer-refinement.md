# F3 事件消费者机器化增量
原100的80个事件真实产生条件与消费职责不变；解析为逐消费关系，并为32个新操作补17个事实事件候选（独立Schema，未加入原80事件集合）。本地目录共97项候选事件、144条消费关系，10条显式待定业务键或fan-out等，不代表其他关系通过验收。禁止EventConsumed递归Outbox。所有业务fixture为not_run。

事务：事件生产和权威事实+receipt同事务；Inbox唯一(consumer_key,event_id)只消除传输重复。可能产生第二event_id的同一商业事实必须使用稳定业务资格键；例如实际付款重复回调不重复履约，退款未知不重复提交，用户/Owner dispatch不同来源但同run/attempt唯一，注销与删除同request/item键。投影重算不能成为第二权威事实；版本/事件序号和提交水位需核。授权撤销由同步门保障，不等待消费者。ReleaseActivated/RolledBack的“各域”不是一个实际消费者ID，需核定注册依赖及每域消费键后才能发布。禁止由观测触发新的观测事件形成循环。

| 新事件 | 产生点 | 消费职责/限制 |
|---|---|---|
| AiConversationCreated | conversation and initial branch committed | ai.conversation_projection：metadata refresh only; owner/user audience isolated |
| AiContextGranted | explicit scoped grant committed | ai.context_projection：grant not egress permission by itself |
| AiMemorySaved | explicit memory persistence and current consent | ai.memory_projection：no body or implicit external disclosure |
| TaskStarted | todo to in_progress committed | analytics.task_projection：does not start focus |
| TaskPaused | in_progress to paused committed | analytics.task_projection：does not pause focus |
| TaskArchived | archive attribute committed without deleting fact | analytics.task_projection：preserve original obligation and history |
| TaskSplitApplied | confirmed draft and child mapping atomically persisted | analytics.task_projection：original obligation counted once; M01 blocked |
| SeriesCreated | root and initial rule version committed | planning.series_materializer：stable occurrence key and finite materialization |
| ReviewCyclePaused | active to paused committed | notification.review_reminder：cancel/disable stale reminders without deleting occurrences |
| ReviewCycleResumed | paused to active committed | notification.review_reminder：re-evaluate actual due list; no duplicate formal occurrence |
| ExamWriterTakenOver | monotonic epoch and verified writer change committed | exam.answer_projection：old authority blocked synchronously; deadline unchanged |
| ExamAnswerCandidateRecorded | independent candidate persisted | exam.candidate_projection：no official answer or score change; M04 blocked |
| ExamAnswerCandidateResolved | candidate disposition committed | exam.candidate_projection：no promotion to sealed strict answer |
| MaterialBookmarkCreated | fixed version bookmark persisted | material.reading_projection：current access gate; not time fact |
| FriendshipRemoved | relationship ended and dependent grants invalidated | social.friend_projection：authority gate before projection |
| RoomDissolved | room terminal authority and access barrier committed | social.room_projection：no personal timer stop; cleanup separately idempotent |
| ChallengeParticipationWithdrawn | participant withdrawal committed | incentive.rank_projection：remove according to current privacy; no blind confiscation |

新事件仅最小引用，事件类型及聚合枚举候选，所有参数、实际消费者和完整80旧payload语义继续待评审。
