# F2 共学、社区、星光、习惯及内容 · 字段字典
状态：Proposed（ENG-D01–06方向Approved）。49个候选逻辑表。所有字段默认NOT NULL，?为可空；公共字段及类型见69。字段逐项列明，物理列长度、枚举成员、保留期、约束实现及索引实测仍需冻结。无DDL。
## social.friend_requests
作用域：用户账户。PK=id；另UNIQUE(account_id,id)，领域守卫见下。
| 字段 | 类型 | NULL | 关系/说明 |
|---|---|---|---|
| id | UUID | NO | PK；稳定ID |
| created_at | TIMESTAMPTZ | NO | 服务端创建UTC |
| revision | BIGINT | NO | CAS/事实版本；事件表用于源版本，不通用更新 |
| account_id | UUID | NO | FK→accounts.id |
| recipient_id | UUID | NO | FK→accounts.id |
| state | TEXT | NO | 按字段名及本表规则；JSON须注册schema |
| message | TEXT | YES | 按字段名及本表规则；JSON须注册schema |
| responded_at | TIMESTAMPTZ | YES | 按字段名及本表规则；JSON须注册schema |

业务唯一键：无额外普通UNIQUE；条件唯一按守卫。候选索引：recipient_id,state,created_at;account_id,state。约束：双向确认；同方向pending条件唯一，反向冲突锁双方。

## social.friendships
作用域：全局或跨主体受控。PK=id；领域守卫见下。
| 字段 | 类型 | NULL | 关系/说明 |
|---|---|---|---|
| id | UUID | NO | PK；稳定ID |
| created_at | TIMESTAMPTZ | NO | 服务端创建UTC |
| revision | BIGINT | NO | CAS/事实版本；事件表用于源版本，不通用更新 |
| account_low | UUID | NO | FK→accounts.id |
| account_high | UUID | NO | FK→accounts.id |
| state | TEXT | NO | 按字段名及本表规则；JSON须注册schema |
| accepted_at | TIMESTAMPTZ | NO | 按字段名及本表规则；JSON须注册schema |
| ended_at | TIMESTAMPTZ | YES | 按字段名及本表规则；JSON须注册schema |

业务唯一键：account_low,account_high。候选索引：account_high,state;account_low,state。约束：规范排序、不同账号；拉黑不恢复。

## social.blocks
作用域：用户账户。PK=id；另UNIQUE(account_id,id)，领域守卫见下。
| 字段 | 类型 | NULL | 关系/说明 |
|---|---|---|---|
| id | UUID | NO | PK；稳定ID |
| created_at | TIMESTAMPTZ | NO | 服务端创建UTC |
| revision | BIGINT | NO | CAS/事实版本；事件表用于源版本，不通用更新 |
| account_id | UUID | NO | FK→accounts.id |
| blocked_id | UUID | NO | FK→accounts.id |
| revoked_at | TIMESTAMPTZ | YES | 按字段名及本表规则；JSON须注册schema |

业务唯一键：account_id,blocked_id。候选索引：blocked_id。约束：不能拉黑自己；撤销不恢复关系。

## social.match_preferences
作用域：用户账户。PK=id；另UNIQUE(account_id,id)，领域守卫见下。
| 字段 | 类型 | NULL | 关系/说明 |
|---|---|---|---|
| id | UUID | NO | PK；稳定ID |
| created_at | TIMESTAMPTZ | NO | 服务端创建UTC |
| revision | BIGINT | NO | CAS/事实版本；事件表用于源版本，不通用更新 |
| account_id | UUID | NO | FK→accounts.id |
| enabled | BOOLEAN | NO | 按字段名及本表规则；JSON须注册schema |
| allowed_fields | JSONB（注册结构） | NO | 按字段名及本表规则；JSON须注册schema |
| preferences | JSONB（注册结构） | NO | 按字段名及本表规则；JSON须注册schema |

业务唯一键：account_id。候选索引：enabled。约束：显式自愿匹配。

## social.rooms
作用域：全局或跨主体受控。PK=id；领域守卫见下。
| 字段 | 类型 | NULL | 关系/说明 |
|---|---|---|---|
| id | UUID | NO | PK；稳定ID |
| created_at | TIMESTAMPTZ | NO | 服务端创建UTC |
| revision | BIGINT | NO | CAS/事实版本；事件表用于源版本，不通用更新 |
| host_id | UUID | NO | FK→accounts.id |
| room_kind | TEXT | NO | 按字段名及本表规则；JSON须注册schema |
| discoverability | TEXT | NO | 按字段名及本表规则；JSON须注册schema |
| admission_mode | TEXT | NO | 按字段名及本表规则；JSON须注册schema |
| title | TEXT | NO | 按字段名及本表规则；JSON须注册schema |
| rules | TEXT | YES | 按字段名及本表规则；JSON须注册schema |
| member_limit | INTEGER | NO | 按字段名及本表规则；JSON须注册schema |
| online_limit | INTEGER | NO | 按字段名及本表规则；JSON须注册schema |
| media_limit | INTEGER | NO | 按字段名及本表规则；JSON须注册schema |
| state | TEXT | NO | 按字段名及本表规则；JSON须注册schema |
| policy_version | BIGINT | NO | 按字段名及本表规则；JSON须注册schema |

业务唯一键：无额外普通UNIQUE；条件唯一按守卫。候选索引：discoverability,state;host_id,state。约束：成员、在线、媒体容量独立。

## social.room_memberships
作用域：用户账户。PK=id；另UNIQUE(account_id,id)，领域守卫见下。
| 字段 | 类型 | NULL | 关系/说明 |
|---|---|---|---|
| id | UUID | NO | PK；稳定ID |
| created_at | TIMESTAMPTZ | NO | 服务端创建UTC |
| revision | BIGINT | NO | CAS/事实版本；事件表用于源版本，不通用更新 |
| account_id | UUID | NO | FK→accounts.id |
| room_id | UUID | NO | FK→rooms.id |
| role | TEXT | NO | 按字段名及本表规则；JSON须注册schema |
| state | TEXT | NO | 按字段名及本表规则；JSON须注册schema |
| joined_at | TIMESTAMPTZ | YES | 按字段名及本表规则；JSON须注册schema |
| left_at | TIMESTAMPTZ | YES | 按字段名及本表规则；JSON须注册schema |

业务唯一键：room_id,account_id。候选索引：account_id,state;room_id,state。约束：房主/协管及成员独立；到期不静默踢人。

## social.room_join_requests
作用域：用户账户。PK=id；另UNIQUE(account_id,id)，领域守卫见下。
| 字段 | 类型 | NULL | 关系/说明 |
|---|---|---|---|
| id | UUID | NO | PK；稳定ID |
| created_at | TIMESTAMPTZ | NO | 服务端创建UTC |
| revision | BIGINT | NO | CAS/事实版本；事件表用于源版本，不通用更新 |
| account_id | UUID | NO | FK→accounts.id |
| room_id | UUID | NO | FK→rooms.id |
| state | TEXT | NO | 按字段名及本表规则；JSON须注册schema |
| reason | TEXT | YES | 按字段名及本表规则；JSON须注册schema |
| reviewed_by | UUID | YES | FK→accounts.id |
| reviewed_at | TIMESTAMPTZ | YES | 按字段名及本表规则；JSON须注册schema |

业务唯一键：无额外普通UNIQUE；条件唯一按守卫。候选索引：room_id,state,created_at;account_id,state。约束：同账号同房pending条件唯一。

## social.room_invites
作用域：全局或跨主体受控。PK=id；领域守卫见下。
| 字段 | 类型 | NULL | 关系/说明 |
|---|---|---|---|
| id | UUID | NO | PK；稳定ID |
| created_at | TIMESTAMPTZ | NO | 服务端创建UTC |
| revision | BIGINT | NO | CAS/事实版本；事件表用于源版本，不通用更新 |
| room_id | UUID | NO | FK→rooms.id |
| creator_id | UUID | NO | FK→accounts.id |
| digest | BYTEA | NO | 按字段名及本表规则；JSON须注册schema |
| max_uses | INTEGER | YES | 按字段名及本表规则；JSON须注册schema |
| used_count | INTEGER | NO | 按字段名及本表规则；JSON须注册schema |
| expires_at | TIMESTAMPTZ | YES | 按字段名及本表规则；JSON须注册schema |
| state | TEXT | NO | 按字段名及本表规则；JSON须注册schema |

业务唯一键：digest。候选索引：room_id,state。约束：高熵摘要、独立用途。

## social.room_invite_redemptions
作用域：用户账户。PK=id；另UNIQUE(account_id,id)，领域守卫见下。
| 字段 | 类型 | NULL | 关系/说明 |
|---|---|---|---|
| id | UUID | NO | PK；稳定ID |
| created_at | TIMESTAMPTZ | NO | 服务端创建UTC |
| revision | BIGINT | NO | CAS/事实版本；事件表用于源版本，不通用更新 |
| account_id | UUID | NO | FK→accounts.id |
| invite_id | UUID | NO | FK→room_invites.id |
| membership_id | UUID | NO | FK→room_memberships.id |

业务唯一键：invite_id,account_id。候选索引：membership_id。约束：核销幂等。

## social.room_transfer_requests
作用域：全局或跨主体受控。PK=id；领域守卫见下。
| 字段 | 类型 | NULL | 关系/说明 |
|---|---|---|---|
| id | UUID | NO | PK；稳定ID |
| created_at | TIMESTAMPTZ | NO | 服务端创建UTC |
| revision | BIGINT | NO | CAS/事实版本；事件表用于源版本，不通用更新 |
| room_id | UUID | NO | FK→rooms.id |
| from_account | UUID | NO | FK→accounts.id |
| to_account | UUID | NO | FK→accounts.id |
| state | TEXT | NO | 按字段名及本表规则；JSON须注册schema |
| accepted_at | TIMESTAMPTZ | YES | 按字段名及本表规则；JSON须注册schema |

业务唯一键：无额外普通UNIQUE；条件唯一按守卫。候选索引：room_id,state。约束：双方确认，旧host仍有效直到原子转让。

## social.position_epochs
作用域：用户账户。PK=id；另UNIQUE(account_id,id)，领域守卫见下。
| 字段 | 类型 | NULL | 关系/说明 |
|---|---|---|---|
| id | UUID | NO | PK；稳定ID |
| created_at | TIMESTAMPTZ | NO | 服务端创建UTC |
| revision | BIGINT | NO | CAS/事实版本；事件表用于源版本，不通用更新 |
| account_id | UUID | NO | FK→accounts.id |
| last_epoch | BIGINT | NO | 按字段名及本表规则；JSON须注册schema |

业务唯一键：account_id。候选索引：account_id。约束：单调计数。

## social.room_positions
作用域：用户账户。PK=id；另UNIQUE(account_id,id)，领域守卫见下。
| 字段 | 类型 | NULL | 关系/说明 |
|---|---|---|---|
| id | UUID | NO | PK；稳定ID |
| created_at | TIMESTAMPTZ | NO | 服务端创建UTC |
| revision | BIGINT | NO | CAS/事实版本；事件表用于源版本，不通用更新 |
| account_id | UUID | NO | FK→accounts.id |
| room_id | UUID | NO | FK→rooms.id |
| membership_id | UUID | NO | FK→room_memberships.id |
| epoch | BIGINT | NO | 按字段名及本表规则；JSON须注册schema |
| entered_at | TIMESTAMPTZ | NO | 按字段名及本表规则；JSON须注册schema |
| exited_at | TIMESTAMPTZ | YES | 按字段名及本表规则；JSON须注册schema |
| state | TEXT | NO | 按字段名及本表规则；JSON须注册schema |

业务唯一键：account_id,epoch。候选索引：room_id,state;account_id,state。约束：同账号一个current位置；离房不停止计时。

## social.presence_devices
作用域：用户账户。PK=id；另UNIQUE(account_id,id)，领域守卫见下。
| 字段 | 类型 | NULL | 关系/说明 |
|---|---|---|---|
| id | UUID | NO | PK；稳定ID |
| created_at | TIMESTAMPTZ | NO | 服务端创建UTC |
| revision | BIGINT | NO | CAS/事实版本；事件表用于源版本，不通用更新 |
| account_id | UUID | NO | FK→accounts.id |
| device_id | UUID | NO | FK→devices.id |
| room_position_id | UUID | YES | FK→room_positions.id |
| last_heartbeat_at | TIMESTAMPTZ | NO | 按字段名及本表规则；JSON须注册schema |
| state | TEXT | NO | 按字段名及本表规则；JSON须注册schema |

业务唯一键：account_id,device_id。候选索引：room_position_id,last_heartbeat_at。约束：多设备聚合，账号设备归属核验。

## social.room_seat_leases
作用域：用户账户。PK=id；另UNIQUE(account_id,id)，领域守卫见下。
| 字段 | 类型 | NULL | 关系/说明 |
|---|---|---|---|
| id | UUID | NO | PK；稳定ID |
| created_at | TIMESTAMPTZ | NO | 服务端创建UTC |
| revision | BIGINT | NO | CAS/事实版本；事件表用于源版本，不通用更新 |
| account_id | UUID | NO | FK→accounts.id |
| room_id | UUID | NO | FK→rooms.id |
| position_id | UUID | NO | FK→room_positions.id |
| expires_at | TIMESTAMPTZ | NO | 按字段名及本表规则；JSON须注册schema |
| released_at | TIMESTAMPTZ | YES | 按字段名及本表规则；JSON须注册schema |

业务唯一键：无额外普通UNIQUE；条件唯一按守卫。候选索引：room_id,released_at,expires_at;account_id。约束：每账号/房有效在线席位一份，容量锁room。

## social.media_grants
作用域：用户账户。PK=id；另UNIQUE(account_id,id)，领域守卫见下。
| 字段 | 类型 | NULL | 关系/说明 |
|---|---|---|---|
| id | UUID | NO | PK；稳定ID |
| created_at | TIMESTAMPTZ | NO | 服务端创建UTC |
| revision | BIGINT | NO | CAS/事实版本；事件表用于源版本，不通用更新 |
| account_id | UUID | NO | FK→accounts.id |
| room_id | UUID | NO | FK→rooms.id |
| position_id | UUID | NO | FK→room_positions.id |
| media_kind | TEXT | NO | 按字段名及本表规则；JSON须注册schema |
| permission_epoch | BIGINT | NO | 按字段名及本表规则；JSON须注册schema |
| state | TEXT | NO | 按字段名及本表规则；JSON须注册schema |
| expires_at | TIMESTAMPTZ | YES | 按字段名及本表规则；JSON须注册schema |

业务唯一键：无额外普通UNIQUE；条件唯一按守卫。候选索引：room_id,state;account_id,state。约束：音视频屏幕共享另发布门，默认关闭。

## social.share_grants
作用域：用户账户。PK=id；另UNIQUE(account_id,id)，领域守卫见下。
| 字段 | 类型 | NULL | 关系/说明 |
|---|---|---|---|
| id | UUID | NO | PK；稳定ID |
| created_at | TIMESTAMPTZ | NO | 服务端创建UTC |
| revision | BIGINT | NO | CAS/事实版本；事件表用于源版本，不通用更新 |
| account_id | UUID | NO | FK→accounts.id |
| target_kind | TEXT | NO | 按字段名及本表规则；JSON须注册schema |
| target_ref | UUID | NO | 按字段名及本表规则；JSON须注册schema |
| target_revision | BIGINT | YES | 按字段名及本表规则；JSON须注册schema |
| grantee_account_id | UUID | YES | FK→accounts.id |
| grantee_room_id | UUID | YES | FK→rooms.id |
| audience_kind | TEXT | NO | 按字段名及本表规则；JSON须注册schema |
| field_mask | JSONB（注册结构） | NO | 按字段名及本表规则；JSON须注册schema |
| history_from | TIMESTAMPTZ | YES | 按字段名及本表规则；JSON须注册schema |
| history_to | TIMESTAMPTZ | YES | 按字段名及本表规则；JSON须注册schema |
| permission_epoch | BIGINT | NO | 按字段名及本表规则；JSON须注册schema |
| expires_at | TIMESTAMPTZ | YES | 按字段名及本表规则；JSON须注册schema |
| revoked_at | TIMESTAMPTZ | YES | 按字段名及本表规则；JSON须注册schema |

业务唯一键：无额外普通UNIQUE；条件唯一按守卫。候选索引：account_id,target_kind,target_ref;grantee_account_id,expires_at;grantee_room_id,expires_at。约束：受众按kind互斥；当前授权逐次核验，不复制隐私数据。

## social.message_threads
作用域：全局或跨主体受控。PK=id；领域守卫见下。
| 字段 | 类型 | NULL | 关系/说明 |
|---|---|---|---|
| id | UUID | NO | PK；稳定ID |
| created_at | TIMESTAMPTZ | NO | 服务端创建UTC |
| revision | BIGINT | NO | CAS/事实版本；事件表用于源版本，不通用更新 |
| kind | TEXT | NO | 按字段名及本表规则；JSON须注册schema |
| room_id | UUID | YES | FK→rooms.id |
| account_low | UUID | YES | FK→accounts.id |
| account_high | UUID | YES | FK→accounts.id |
| state | TEXT | NO | 按字段名及本表规则；JSON须注册schema |
| last_seq | BIGINT | NO | 按字段名及本表规则；JSON须注册schema |

业务唯一键：无额外普通UNIQUE；条件唯一按守卫。候选索引：room_id;account_low,account_high。约束：私信两主体/房间互斥，各类型条件唯一。

## social.social_messages
作用域：全局或跨主体受控。PK=id；领域守卫见下。
| 字段 | 类型 | NULL | 关系/说明 |
|---|---|---|---|
| id | UUID | NO | PK；稳定ID |
| created_at | TIMESTAMPTZ | NO | 服务端创建UTC |
| revision | BIGINT | NO | CAS/事实版本；事件表用于源版本，不通用更新 |
| thread_id | UUID | NO | FK→message_threads.id |
| sender_id | UUID | NO | FK→accounts.id |
| client_message_key | TEXT | NO | 按字段名及本表规则；JSON须注册schema |
| seq | BIGINT | NO | 按字段名及本表规则；JSON须注册schema |
| body | TEXT | YES | 按字段名及本表规则；JSON须注册schema |
| object_id | UUID | YES | FK→objects.id |
| state | TEXT | NO | 按字段名及本表规则；JSON须注册schema |
| sent_at | TIMESTAMPTZ | NO | 按字段名及本表规则；JSON须注册schema |

业务唯一键：thread_id,seq;thread_id,sender_id,client_message_key。候选索引：thread_id,sent_at。约束：成员及历史权限校验；撤回非保证未看。

## social.message_reads
作用域：用户账户。PK=id；另UNIQUE(account_id,id)，领域守卫见下。
| 字段 | 类型 | NULL | 关系/说明 |
|---|---|---|---|
| id | UUID | NO | PK；稳定ID |
| created_at | TIMESTAMPTZ | NO | 服务端创建UTC |
| revision | BIGINT | NO | CAS/事实版本；事件表用于源版本，不通用更新 |
| account_id | UUID | NO | FK→accounts.id |
| thread_id | UUID | NO | FK→message_threads.id |
| last_read_seq | BIGINT | NO | 按字段名及本表规则；JSON须注册schema |

业务唯一键：thread_id,account_id。候选索引：account_id。约束：只读游标单调；已读可关闭。

## social.room_goals
作用域：用户账户。PK=id；另UNIQUE(account_id,id)，领域守卫见下。
| 字段 | 类型 | NULL | 关系/说明 |
|---|---|---|---|
| id | UUID | NO | PK；稳定ID |
| created_at | TIMESTAMPTZ | NO | 服务端创建UTC |
| revision | BIGINT | NO | CAS/事实版本；事件表用于源版本，不通用更新 |
| account_id | UUID | NO | FK→accounts.id |
| room_id | UUID | NO | FK→rooms.id |
| title | TEXT | NO | 按字段名及本表规则；JSON须注册schema |
| target_seconds | BIGINT | YES | 按字段名及本表规则；JSON须注册schema |
| state | TEXT | NO | 按字段名及本表规则；JSON须注册schema |

业务唯一键：无额外普通UNIQUE；条件唯一按守卫。候选索引：room_id,state。约束：个人共学目标非时长事实。

## content.publications
作用域：用户账户。PK=id；另UNIQUE(account_id,id)，领域守卫见下。
| 字段 | 类型 | NULL | 关系/说明 |
|---|---|---|---|
| id | UUID | NO | PK；稳定ID |
| created_at | TIMESTAMPTZ | NO | 服务端创建UTC |
| revision | BIGINT | NO | CAS/事实版本；事件表用于源版本，不通用更新 |
| account_id | UUID | NO | FK→accounts.id |
| kind | TEXT | NO | 按字段名及本表规则；JSON须注册schema |
| state | TEXT | NO | 按字段名及本表规则；JSON须注册schema |
| current_version | BIGINT | NO | 按字段名及本表规则；JSON须注册schema |
| published_version | BIGINT | YES | 按字段名及本表规则；JSON须注册schema |

业务唯一键：无额外普通UNIQUE；条件唯一按守卫。候选索引：account_id,kind,state。约束：动态/资料/励志投稿候选；公共审批按类型策略。

## content.publication_versions
作用域：用户账户。PK=id；另UNIQUE(account_id,id)，领域守卫见下。
| 字段 | 类型 | NULL | 关系/说明 |
|---|---|---|---|
| id | UUID | NO | PK；稳定ID |
| created_at | TIMESTAMPTZ | NO | 服务端创建UTC |
| revision | BIGINT | NO | CAS/事实版本；事件表用于源版本，不通用更新 |
| account_id | UUID | NO | FK→accounts.id |
| publication_id | UUID | NO | FK→publications.id |
| version | BIGINT | NO | 按字段名及本表规则；JSON须注册schema |
| title | TEXT | YES | 按字段名及本表规则；JSON须注册schema |
| body | TEXT | YES | 按字段名及本表规则；JSON须注册schema |
| material_version_id | UUID | YES | FK→material_versions.id |
| source_ref | TEXT | YES | 按字段名及本表规则；JSON须注册schema |
| license_state | TEXT | NO | 按字段名及本表规则；JSON须注册schema |
| state | TEXT | NO | 按字段名及本表规则；JSON须注册schema |

业务唯一键：publication_id,version。候选索引：publication_id,state。约束：公开版本不得包含私人笔记；审核前不发布。

## content.publication_assets
作用域：用户账户。PK=id；另UNIQUE(account_id,id)，领域守卫见下。
| 字段 | 类型 | NULL | 关系/说明 |
|---|---|---|---|
| id | UUID | NO | PK；稳定ID |
| created_at | TIMESTAMPTZ | NO | 服务端创建UTC |
| revision | BIGINT | NO | CAS/事实版本；事件表用于源版本，不通用更新 |
| account_id | UUID | NO | FK→accounts.id |
| version_id | UUID | NO | FK→publication_versions.id |
| object_id | UUID | NO | FK→objects.id |
| ordinal | INTEGER | NO | 按字段名及本表规则；JSON须注册schema |

业务唯一键：version_id,ordinal。候选索引：object_id。约束：已授权公共展示/下载范围独立。

## content.moderation_decisions
作用域：全局或跨主体受控。PK=id；领域守卫见下。
| 字段 | 类型 | NULL | 关系/说明 |
|---|---|---|---|
| id | UUID | NO | PK；稳定ID |
| created_at | TIMESTAMPTZ | NO | 服务端创建UTC |
| revision | BIGINT | NO | CAS/事实版本；事件表用于源版本，不通用更新 |
| version_id | UUID | NO | FK→publication_versions.id |
| reviewer_id | UUID | NO | FK→principals.id |
| result | TEXT | NO | 按字段名及本表规则；JSON须注册schema |
| reason | TEXT | YES | 按字段名及本表规则；JSON须注册schema |
| policy_version | BIGINT | NO | 按字段名及本表规则；JSON须注册schema |
| decided_at | TIMESTAMPTZ | NO | 按字段名及本表规则；JSON须注册schema |

业务唯一键：无额外普通UNIQUE；条件唯一按守卫。候选索引：version_id,decided_at。约束：审核不能改原作者内容。

## content.comments
作用域：用户账户。PK=id；另UNIQUE(account_id,id)，领域守卫见下。
| 字段 | 类型 | NULL | 关系/说明 |
|---|---|---|---|
| id | UUID | NO | PK；稳定ID |
| created_at | TIMESTAMPTZ | NO | 服务端创建UTC |
| revision | BIGINT | NO | CAS/事实版本；事件表用于源版本，不通用更新 |
| account_id | UUID | NO | FK→accounts.id |
| publication_id | UUID | NO | FK→publications.id |
| parent_id | UUID | YES | FK→comments.id |
| body | TEXT | NO | 按字段名及本表规则；JSON须注册schema |
| state | TEXT | NO | 按字段名及本表规则；JSON须注册schema |

业务唯一键：无额外普通UNIQUE；条件唯一按守卫。候选索引：publication_id,created_at。约束：同帖父子评论；深度待核；publication_id与parent_id可跨作者，仅在目标可读且parent属于同publication时合法，不能以同账号复合FK拒绝正常公开评论；作者account_id仍不可伪造。

## content.content_reactions
作用域：用户账户。PK=id；另UNIQUE(account_id,id)，领域守卫见下。
| 字段 | 类型 | NULL | 关系/说明 |
|---|---|---|---|
| id | UUID | NO | PK；稳定ID |
| created_at | TIMESTAMPTZ | NO | 服务端创建UTC |
| revision | BIGINT | NO | CAS/事实版本；事件表用于源版本，不通用更新 |
| account_id | UUID | NO | FK→accounts.id |
| publication_id | UUID | NO | FK→publications.id |
| reaction_kind | TEXT | NO | 按字段名及本表规则；JSON须注册schema |

业务唯一键：account_id,publication_id,reaction_kind。候选索引：publication_id,reaction_kind。约束：点赞幂等；publication_id是有权限的跨作者公共引用，不要求publication作者等于反应人。

## content.content_favorites
作用域：用户账户。PK=id；另UNIQUE(account_id,id)，领域守卫见下。
| 字段 | 类型 | NULL | 关系/说明 |
|---|---|---|---|
| id | UUID | NO | PK；稳定ID |
| created_at | TIMESTAMPTZ | NO | 服务端创建UTC |
| revision | BIGINT | NO | CAS/事实版本；事件表用于源版本，不通用更新 |
| account_id | UUID | NO | FK→accounts.id |
| publication_id | UUID | NO | FK→publications.id |

业务唯一键：account_id,publication_id。候选索引：account_id,created_at。约束：私人收藏；publication_id是有权限的跨作者公共引用，不将收藏权视作永续内容访问授权。

## content.reports
作用域：用户账户。PK=id；另UNIQUE(account_id,id)，领域守卫见下。
| 字段 | 类型 | NULL | 关系/说明 |
|---|---|---|---|
| id | UUID | NO | PK；稳定ID |
| created_at | TIMESTAMPTZ | NO | 服务端创建UTC |
| revision | BIGINT | NO | CAS/事实版本；事件表用于源版本，不通用更新 |
| account_id | UUID | NO | FK→accounts.id |
| target_kind | TEXT | NO | 按字段名及本表规则；JSON须注册schema |
| target_ref | UUID | NO | 按字段名及本表规则；JSON须注册schema |
| reason | TEXT | NO | 按字段名及本表规则；JSON须注册schema |
| evidence_ref | TEXT | YES | 按字段名及本表规则；JSON须注册schema |
| state | TEXT | NO | 按字段名及本表规则；JSON须注册schema |

业务唯一键：无额外普通UNIQUE；条件唯一按守卫。候选索引：state,created_at;account_id,state。约束：举报最小必要证据，不读全量私聊。

## content.moderation_actions
作用域：全局或跨主体受控。PK=id；领域守卫见下。
| 字段 | 类型 | NULL | 关系/说明 |
|---|---|---|---|
| id | UUID | NO | PK；稳定ID |
| created_at | TIMESTAMPTZ | NO | 服务端创建UTC |
| revision | BIGINT | NO | CAS/事实版本；事件表用于源版本，不通用更新 |
| report_id | UUID | YES | FK→reports.id |
| actor_id | UUID | NO | FK→principals.id |
| action_kind | TEXT | NO | 按字段名及本表规则；JSON须注册schema |
| target_kind | TEXT | NO | 按字段名及本表规则；JSON须注册schema |
| target_ref | UUID | NO | 按字段名及本表规则；JSON须注册schema |
| reason | TEXT | NO | 按字段名及本表规则；JSON须注册schema |
| starts_at | TIMESTAMPTZ | NO | 按字段名及本表规则；JSON须注册schema |
| expires_at | TIMESTAMPTZ | YES | 按字段名及本表规则；JSON须注册schema |
| state | TEXT | NO | 按字段名及本表规则；JSON须注册schema |

业务唯一键：无额外普通UNIQUE；条件唯一按守卫。候选索引：target_kind,target_ref,state。约束：房主范围与平台Owner区分。

## content.appeals
作用域：用户账户。PK=id；另UNIQUE(account_id,id)，领域守卫见下。
| 字段 | 类型 | NULL | 关系/说明 |
|---|---|---|---|
| id | UUID | NO | PK；稳定ID |
| created_at | TIMESTAMPTZ | NO | 服务端创建UTC |
| revision | BIGINT | NO | CAS/事实版本；事件表用于源版本，不通用更新 |
| account_id | UUID | NO | FK→accounts.id |
| action_id | UUID | NO | FK→moderation_actions.id |
| body | TEXT | NO | 按字段名及本表规则；JSON须注册schema |
| state | TEXT | NO | 按字段名及本表规则；JSON须注册schema |
| resolved_at | TIMESTAMPTZ | YES | 按字段名及本表规则；JSON须注册schema |

业务唯一键：无额外普通UNIQUE；条件唯一按守卫。候选索引：account_id,state;action_id,state。约束：重大处置独立复核门；action_id可能由其他主体执行；只允许本处置受影响主体提交。

## content.asset_catalog
作用域：全局或跨主体受控。PK=id；领域守卫见下。
| 字段 | 类型 | NULL | 关系/说明 |
|---|---|---|---|
| id | UUID | NO | PK；稳定ID |
| created_at | TIMESTAMPTZ | NO | 服务端创建UTC |
| revision | BIGINT | NO | CAS/事实版本；事件表用于源版本，不通用更新 |
| object_id | UUID | NO | FK→objects.id |
| asset_kind | TEXT | NO | 按字段名及本表规则；JSON须注册schema |
| title | TEXT | NO | 按字段名及本表规则；JSON须注册schema |
| alt_text | TEXT | YES | 按字段名及本表规则；JSON须注册schema |
| license_state | TEXT | NO | 按字段名及本表规则；JSON须注册schema |
| source_ref | TEXT | YES | 按字段名及本表规则；JSON须注册schema |
| state | TEXT | NO | 按字段名及本表规则；JSON须注册schema |

业务唯一键：无额外普通UNIQUE；条件唯一按守卫。候选索引：asset_kind,state。约束：校园轮播、主题、声音合法素材；私人对象不自动纳入。

## content.asset_collections
作用域：全局或跨主体受控。PK=id；领域守卫见下。
| 字段 | 类型 | NULL | 关系/说明 |
|---|---|---|---|
| id | UUID | NO | PK；稳定ID |
| created_at | TIMESTAMPTZ | NO | 服务端创建UTC |
| revision | BIGINT | NO | CAS/事实版本；事件表用于源版本，不通用更新 |
| collection_key | TEXT | NO | 按字段名及本表规则；JSON须注册schema |
| version | BIGINT | NO | 按字段名及本表规则；JSON须注册schema |
| kind | TEXT | NO | 按字段名及本表规则；JSON须注册schema |
| institution_id | UUID | YES | FK→institutions.id |
| status | TEXT | NO | 按字段名及本表规则；JSON须注册schema |

业务唯一键：collection_key,version。候选索引：kind,status。约束：已核验公共校园图与通用素材。

## content.asset_collection_items
作用域：全局或跨主体受控。PK=id；领域守卫见下。
| 字段 | 类型 | NULL | 关系/说明 |
|---|---|---|---|
| id | UUID | NO | PK；稳定ID |
| created_at | TIMESTAMPTZ | NO | 服务端创建UTC |
| revision | BIGINT | NO | CAS/事实版本；事件表用于源版本，不通用更新 |
| collection_id | UUID | NO | FK→asset_collections.id |
| asset_id | UUID | NO | FK→asset_catalog.id |
| ordinal | INTEGER | NO | 按字段名及本表规则；JSON须注册schema |

业务唯一键：collection_id,ordinal。候选索引：asset_id。约束：素材排序、授权校验。

## content.editorial_versions
作用域：全局或跨主体受控。PK=id；领域守卫见下。
| 字段 | 类型 | NULL | 关系/说明 |
|---|---|---|---|
| id | UUID | NO | PK；稳定ID |
| created_at | TIMESTAMPTZ | NO | 服务端创建UTC |
| revision | BIGINT | NO | CAS/事实版本；事件表用于源版本，不通用更新 |
| content_key | TEXT | NO | 按字段名及本表规则；JSON须注册schema |
| version | BIGINT | NO | 按字段名及本表规则；JSON须注册schema |
| kind | TEXT | NO | 按字段名及本表规则；JSON须注册schema |
| title | TEXT | YES | 按字段名及本表规则；JSON须注册schema |
| body | TEXT | NO | 按字段名及本表规则；JSON须注册schema |
| source_ref | TEXT | YES | 按字段名及本表规则；JSON须注册schema |
| author_label | TEXT | YES | 按字段名及本表规则；JSON须注册schema |
| license_state | TEXT | NO | 按字段名及本表规则；JSON须注册schema |
| status | TEXT | NO | 按字段名及本表规则；JSON须注册schema |

业务唯一键：content_key,version。候选索引：kind,status。约束：公告/帮助/励志；作者未知不乱署名。

## habit.habits
作用域：用户账户。PK=id；另UNIQUE(account_id,id)，领域守卫见下。
| 字段 | 类型 | NULL | 关系/说明 |
|---|---|---|---|
| id | UUID | NO | PK；稳定ID |
| created_at | TIMESTAMPTZ | NO | 服务端创建UTC |
| revision | BIGINT | NO | CAS/事实版本；事件表用于源版本，不通用更新 |
| account_id | UUID | NO | FK→accounts.id |
| profile_id | UUID | NO | FK→study_profiles.id |
| title | TEXT | NO | 按字段名及本表规则；JSON须注册schema |
| state | TEXT | NO | 按字段名及本表规则；JSON须注册schema |
| current_version | BIGINT | NO | 按字段名及本表规则；JSON须注册schema |

业务唯一键：无额外普通UNIQUE；条件唯一按守卫。候选索引：profile_id,state。约束：与任务独立。

## habit.habit_versions
作用域：用户账户。PK=id；另UNIQUE(account_id,id)，领域守卫见下。
| 字段 | 类型 | NULL | 关系/说明 |
|---|---|---|---|
| id | UUID | NO | PK；稳定ID |
| created_at | TIMESTAMPTZ | NO | 服务端创建UTC |
| revision | BIGINT | NO | CAS/事实版本；事件表用于源版本，不通用更新 |
| account_id | UUID | NO | FK→accounts.id |
| habit_id | UUID | NO | FK→habits.id |
| version | BIGINT | NO | 按字段名及本表规则；JSON须注册schema |
| timezone | TEXT | NO | 按字段名及本表规则；JSON须注册schema |
| rule_schema | JSONB（注册结构） | NO | 按字段名及本表规则；JSON须注册schema |
| target_schema | JSONB（注册结构） | NO | 按字段名及本表规则；JSON须注册schema |

业务唯一键：habit_id,version。候选索引：habit_id。约束：打卡规则版本。

## habit.habit_occurrences
作用域：用户账户。PK=id；另UNIQUE(account_id,id)，领域守卫见下。
| 字段 | 类型 | NULL | 关系/说明 |
|---|---|---|---|
| id | UUID | NO | PK；稳定ID |
| created_at | TIMESTAMPTZ | NO | 服务端创建UTC |
| revision | BIGINT | NO | CAS/事实版本；事件表用于源版本，不通用更新 |
| account_id | UUID | NO | FK→accounts.id |
| habit_id | UUID | NO | FK→habits.id |
| version_id | UUID | NO | FK→habit_versions.id |
| occurrence_key | TEXT | NO | 按字段名及本表规则；JSON须注册schema |
| original_day | DATE | NO | 按字段名及本表规则；JSON须注册schema |
| state | TEXT | NO | 按字段名及本表规则；JSON须注册schema |

业务唯一键：habit_id,occurrence_key。候选索引：account_id,original_day,state。约束：请假/跳过不造学习时长。

## habit.habit_events
作用域：用户账户。PK=id；另UNIQUE(account_id,id)，领域守卫见下。
| 字段 | 类型 | NULL | 关系/说明 |
|---|---|---|---|
| id | UUID | NO | PK；稳定ID |
| created_at | TIMESTAMPTZ | NO | 服务端创建UTC |
| revision | BIGINT | NO | CAS/事实版本；事件表用于源版本，不通用更新 |
| account_id | UUID | NO | FK→accounts.id |
| occurrence_id | UUID | NO | FK→habit_occurrences.id |
| kind | TEXT | NO | 按字段名及本表规则；JSON须注册schema |
| source_kind | TEXT | NO | 按字段名及本表规则；JSON须注册schema |
| fact_ref | UUID | YES | 按字段名及本表规则；JSON须注册schema |
| actual_at | TIMESTAMPTZ | NO | 按字段名及本表规则；JSON须注册schema |
| reason | TEXT | YES | 按字段名及本表规则；JSON须注册schema |

业务唯一键：occurrence_id,revision。候选索引：account_id,actual_at。约束：唯一实例结算，历史修订不覆盖。

## incentive.challenge_versions
作用域：全局或跨主体受控。PK=id；领域守卫见下。
| 字段 | 类型 | NULL | 关系/说明 |
|---|---|---|---|
| id | UUID | NO | PK；稳定ID |
| created_at | TIMESTAMPTZ | NO | 服务端创建UTC |
| revision | BIGINT | NO | CAS/事实版本；事件表用于源版本，不通用更新 |
| challenge_key | TEXT | NO | 按字段名及本表规则；JSON须注册schema |
| version | BIGINT | NO | 按字段名及本表规则；JSON须注册schema |
| title | TEXT | NO | 按字段名及本表规则；JSON须注册schema |
| timezone | TEXT | NO | 按字段名及本表规则；JSON须注册schema |
| starts_at | TIMESTAMPTZ | NO | 按字段名及本表规则；JSON须注册schema |
| ends_at | TIMESTAMPTZ | NO | 按字段名及本表规则；JSON须注册schema |
| eligibility_schema | JSONB（注册结构） | NO | 按字段名及本表规则；JSON须注册schema |
| reward_schema | JSONB（注册结构） | NO | 按字段名及本表规则；JSON须注册schema |
| budget | BIGINT | NO | 按字段名及本表规则；JSON须注册schema |
| state | TEXT | NO | 按字段名及本表规则；JSON须注册schema |

业务唯一键：challenge_key,version。候选索引：state,starts_at。约束：版本锁定、合规事实、自愿参与。

## incentive.challenge_participants
作用域：用户账户。PK=id；另UNIQUE(account_id,id)，领域守卫见下。
| 字段 | 类型 | NULL | 关系/说明 |
|---|---|---|---|
| id | UUID | NO | PK；稳定ID |
| created_at | TIMESTAMPTZ | NO | 服务端创建UTC |
| revision | BIGINT | NO | CAS/事实版本；事件表用于源版本，不通用更新 |
| account_id | UUID | NO | FK→accounts.id |
| challenge_version_id | UUID | NO | FK→challenge_versions.id |
| state | TEXT | NO | 按字段名及本表规则；JSON须注册schema |
| enrolled_at | TIMESTAMPTZ | NO | 按字段名及本表规则；JSON须注册schema |
| withdrawn_at | TIMESTAMPTZ | YES | 按字段名及本表规则；JSON须注册schema |
| permission_epoch | BIGINT | NO | 按字段名及本表规则；JSON须注册schema |

业务唯一键：challenge_version_id,account_id。候选索引：challenge_version_id,state。约束：退出不影响普通学习。

## incentive.award_eligibilities
作用域：用户账户。PK=id；另UNIQUE(account_id,id)，领域守卫见下。
| 字段 | 类型 | NULL | 关系/说明 |
|---|---|---|---|
| id | UUID | NO | PK；稳定ID |
| created_at | TIMESTAMPTZ | NO | 服务端创建UTC |
| revision | BIGINT | NO | CAS/事实版本；事件表用于源版本，不通用更新 |
| account_id | UUID | NO | FK→accounts.id |
| source_domain | TEXT | NO | 按字段名及本表规则；JSON须注册schema |
| source_fact_id | UUID | NO | 按字段名及本表规则；JSON须注册schema |
| rule_family | TEXT | NO | 按字段名及本表规则；JSON须注册schema |
| window_key | TEXT | NO | 按字段名及本表规则；JSON须注册schema |
| policy_version | BIGINT | NO | 按字段名及本表规则；JSON须注册schema |
| state | TEXT | NO | 按字段名及本表规则；JSON须注册schema |
| reason | TEXT | YES | 按字段名及本表规则；JSON须注册schema |

业务唯一键：account_id,source_domain,source_fact_id,rule_family,window_key。候选索引：account_id,state。约束：重开及规则更新不重复授奖。

## incentive.star_accounts
作用域：用户账户。PK=id；另UNIQUE(account_id,id)，领域守卫见下。
| 字段 | 类型 | NULL | 关系/说明 |
|---|---|---|---|
| id | UUID | NO | PK；稳定ID |
| created_at | TIMESTAMPTZ | NO | 服务端创建UTC |
| revision | BIGINT | NO | CAS/事实版本；事件表用于源版本，不通用更新 |
| account_id | UUID | NO | FK→accounts.id |
| available | BIGINT | NO | 按字段名及本表规则；JSON须注册schema |
| reserved | BIGINT | NO | 按字段名及本表规则；JSON须注册schema |
| pending_reversal | BIGINT | NO | 按字段名及本表规则；JSON须注册schema |

业务唯一键：account_id。候选索引：account_id。约束：非负，待抵扣政策未批准不得自动扣。

## incentive.star_ledger
作用域：用户账户。PK=id；另UNIQUE(account_id,id)，领域守卫见下。
| 字段 | 类型 | NULL | 关系/说明 |
|---|---|---|---|
| id | UUID | NO | PK；稳定ID |
| created_at | TIMESTAMPTZ | NO | 服务端创建UTC |
| revision | BIGINT | NO | CAS/事实版本；事件表用于源版本，不通用更新 |
| account_id | UUID | NO | FK→accounts.id |
| star_account_id | UUID | NO | FK→star_accounts.id |
| eligibility_id | UUID | YES | FK→award_eligibilities.id |
| redemption_id | UUID | YES | FK→reward_redemptions.id |
| event_kind | TEXT | NO | 按字段名及本表规则；JSON须注册schema |
| delta_available | BIGINT | NO | 按字段名及本表规则；JSON须注册schema |
| delta_reserved | BIGINT | NO | 按字段名及本表规则；JSON须注册schema |
| delta_pending | BIGINT | NO | 按字段名及本表规则；JSON须注册schema |
| event_key | TEXT | NO | 按字段名及本表规则；JSON须注册schema |
| reverses_id | UUID | YES | FK→star_ledger.id |
| occurred_at | TIMESTAMPTZ | NO | 按字段名及本表规则；JSON须注册schema |

业务唯一键：star_account_id,event_key。候选索引：star_account_id,occurred_at。约束：独立账本不可兑Token/钱；冲正不负余额。

## incentive.reward_versions
作用域：全局或跨主体受控。PK=id；领域守卫见下。
| 字段 | 类型 | NULL | 关系/说明 |
|---|---|---|---|
| id | UUID | NO | PK；稳定ID |
| created_at | TIMESTAMPTZ | NO | 服务端创建UTC |
| revision | BIGINT | NO | CAS/事实版本；事件表用于源版本，不通用更新 |
| reward_key | TEXT | NO | 按字段名及本表规则；JSON须注册schema |
| version | BIGINT | NO | 按字段名及本表规则；JSON须注册schema |
| kind | TEXT | NO | 按字段名及本表规则；JSON须注册schema |
| title | TEXT | NO | 按字段名及本表规则；JSON须注册schema |
| star_cost | BIGINT | YES | 按字段名及本表规则；JSON须注册schema |
| stock_limit | BIGINT | YES | 按字段名及本表规则；JSON须注册schema |
| state | TEXT | NO | 按字段名及本表规则；JSON须注册schema |

业务唯一键：reward_key,version。候选索引：state。约束：仅已核验虚拟奖励；实物另审。

## incentive.personal_rewards
作用域：用户账户。PK=id；另UNIQUE(account_id,id)，领域守卫见下。
| 字段 | 类型 | NULL | 关系/说明 |
|---|---|---|---|
| id | UUID | NO | PK；稳定ID |
| created_at | TIMESTAMPTZ | NO | 服务端创建UTC |
| revision | BIGINT | NO | CAS/事实版本；事件表用于源版本，不通用更新 |
| account_id | UUID | NO | FK→accounts.id |
| title | TEXT | NO | 按字段名及本表规则；JSON须注册schema |
| self_goal | TEXT | YES | 按字段名及本表规则；JSON须注册schema |
| state | TEXT | NO | 按字段名及本表规则；JSON须注册schema |

业务唯一键：无额外普通UNIQUE；条件唯一按守卫。候选索引：account_id,state。约束：自定义个人激励不承诺平台履约。

## incentive.reward_redemptions
作用域：用户账户。PK=id；另UNIQUE(account_id,id)，领域守卫见下。
| 字段 | 类型 | NULL | 关系/说明 |
|---|---|---|---|
| id | UUID | NO | PK；稳定ID |
| created_at | TIMESTAMPTZ | NO | 服务端创建UTC |
| revision | BIGINT | NO | CAS/事实版本；事件表用于源版本，不通用更新 |
| account_id | UUID | NO | FK→accounts.id |
| reward_version_id | UUID | NO | FK→reward_versions.id |
| star_account_id | UUID | NO | FK→star_accounts.id |
| state | TEXT | NO | 按字段名及本表规则；JSON须注册schema |
| cost | BIGINT | NO | 按字段名及本表规则；JSON须注册schema |
| quote_hash | BYTEA | NO | 按字段名及本表规则；JSON须注册schema |
| fulfillment_ref | TEXT | YES | 按字段名及本表规则；JSON须注册schema |

业务唯一键：无额外普通UNIQUE；条件唯一按守卫。候选索引：account_id,state,created_at;reward_version_id,state。约束：星光及库存原子预占，失败释放。

## incentive.leaderboard_generations
作用域：全局或跨主体受控。PK=id；领域守卫见下。
| 字段 | 类型 | NULL | 关系/说明 |
|---|---|---|---|
| id | UUID | NO | PK；稳定ID |
| created_at | TIMESTAMPTZ | NO | 服务端创建UTC |
| revision | BIGINT | NO | CAS/事实版本；事件表用于源版本，不通用更新 |
| board_key | TEXT | NO | 按字段名及本表规则；JSON须注册schema |
| generation | BIGINT | NO | 按字段名及本表规则；JSON须注册schema |
| room_id | UUID | YES | FK→rooms.id |
| challenge_version_id | UUID | YES | FK→challenge_versions.id |
| period_start | TIMESTAMPTZ | NO | 按字段名及本表规则；JSON须注册schema |
| period_end | TIMESTAMPTZ | NO | 按字段名及本表规则；JSON须注册schema |
| watermark | BIGINT | NO | 按字段名及本表规则；JSON须注册schema |
| state | TEXT | NO | 按字段名及本表规则；JSON须注册schema |

业务唯一键：board_key,generation。候选索引：board_key,state。约束：全站/房间/挑战独立，当前授权过滤。

## incentive.leaderboard_entries
作用域：用户账户。PK=id；另UNIQUE(account_id,id)，领域守卫见下。
| 字段 | 类型 | NULL | 关系/说明 |
|---|---|---|---|
| id | UUID | NO | PK；稳定ID |
| created_at | TIMESTAMPTZ | NO | 服务端创建UTC |
| revision | BIGINT | NO | CAS/事实版本；事件表用于源版本，不通用更新 |
| account_id | UUID | NO | FK→accounts.id |
| generation_id | UUID | NO | FK→leaderboard_generations.id |
| value_seconds | BIGINT | YES | 按字段名及本表规则；JSON须注册schema |
| value_count | BIGINT | YES | 按字段名及本表规则；JSON须注册schema |
| eligibility_state | TEXT | NO | 按字段名及本表规则；JSON须注册schema |

业务唯一键：generation_id,account_id。候选索引：generation_id,value_seconds。约束：隐藏者不从排序/计数推断；只合规证据；排名读请求重新检查viewer及当前授权，不以历史generation作访问凭证。

## content.paper_publication_approvals
作用域：全局或跨主体受控。PK=id；领域守卫见下。
| 字段 | 类型 | NULL | 关系/说明 |
|---|---|---|---|
| id | UUID | NO | PK；稳定ID |
| created_at | TIMESTAMPTZ | NO | 服务端创建UTC |
| revision | BIGINT | NO | CAS/事实版本；事件表用于源版本，不通用更新 |
| paper_version_id | UUID | NO | FK→paper_versions.id |
| source_document_id | UUID | YES | FK→source_documents.id |
| reviewer_id | UUID | NO | FK→principals.id |
| rights_scope | JSONB（注册结构） | NO | 展示/作答/下载/AI外发权限分别核定 |
| evidence_ref | TEXT | NO | 授权及来源证据引用 |
| state | TEXT | NO | 审核与撤回状态 |
| approved_at | TIMESTAMPTZ | YES | 真实批准时间 |
| withdrawn_at | TIMESTAMPTZ | YES | 当前撤回时间 |

业务唯一键：无额外普通UNIQUE；条件唯一按守卫。候选索引：paper_version_id,state;reviewer_id,approved_at。约束：仅public卷的固定版本在证据及使用授权通过后可发布；同版本至多一条当前生效批准，撤回阻断新增访问/下载/AI外发；已有私人考试成绩和本人作答按个人数据权利保留，不能继续泄露已撤权的题面或参考答案；审核不修改试卷事实。
