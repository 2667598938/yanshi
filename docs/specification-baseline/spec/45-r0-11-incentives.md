# R0-11 排行、挑战与星光
状态：R0-11产品原则 Approved；派生工程细则 Proposed；依FOCUS-D05、STAT-D01/02/07、BILL-D01；全部not_run。
## 排行口径
个人统计含校验补录/离线/修订，竞争和自动奖励默认仅合规在线事实；在线不证明注意力。榜单默认关闭、自愿参与/退出、可用榜单昵称（不保证匿名）、隐私立即隐藏；好友/房间/活动优先，全站公开榜非首发必需，不默认公开考试分数目标。未授权、待裁决、未知非0；展示范围/规则/水位、并列同分同名次。
成员全站榜=合规有效区间∩周期∩资格/授权；房间榜再∩43房间归属区间；活动目标按合规事实，不按在线时间。榜单统一活动时区，不混用个人归日；默认从参与起计，历史另授权。例全站90min，A30、B20、独处40；A榜30/B榜20，不是90/90。跨榜展示不是平台可加总指标。修订/撤销重算资格，已结算活动保留受限裁决，不公开撤权内容；实时暂定榜及最终结算水位/申诉窗口区分。
## 挑战与习惯
个人/好友/平台挑战可配置时长、阶段、任务、复习等；目标、资格、周期、单位、上限、奖励、退出、隐私、规则版本。草稿→scheduled→active→settling→completed/canceled；参与enrolled→active→completed/withdrawn/pending_review/disqualified。个人自报习惯可记录任务/签到/请假，但竞争性与自动奖励必须合规证据，单纯点击完成不足。请假不制造时长，休息日规则仅影响习惯目标。禁止鼓励熬夜或无上限学习；不参加不损核心功能。已报名锁规则；预算/人数/每人上限事务控制，不事后降低承诺；紧急停止新报名并告知已有参与者。source_fact_id+rule_family+eligibility_window+participant唯一，规则版本更新不重复发，明确叠加家族；异常待核验及申诉，不自动封禁。
## 星光账本
stars.py:7–17/25–35固定focus10/task5/checkin5/paper5/review2及25min门槛；task ref含revision、paper录分发奖；38–59已有源事件唯一保护；63–75收入减兑换；v3.py:378–408账户写锁/余额校验但端点未见客户端幂等键，重复请求可独立兑换。旧数值不继承。
星光非现金非Token，不充值、转赠、提现、兑换AI额度。个人自定义奖励仅自我激励记录，不承诺平台交付；经核验官方虚拟徽章/主题可候选兑换，实物及商业权益商城另审库存、履约、退款及预算。星光不足不限制正常学习。逻辑star_accounts/ledger、award_eligibilities、reward_catalog/version、redemptions；不可变EARN/RESERVE/REDEEM/RELEASE/REVERSAL/REINSTATE，记录source/policy/idempotency/关联原事件/actor/time。合规事实→唯一资格→原子预算→账本；同任务首次合规奖励一次，重开不多发；同轮复习一次，手工录分/单纯签到不自动奖励。Owner规则可配置合规依据、日上限、门槛、数值。余额和预约非负。
兑换报价绑定版本/成本/资格/库存，确认键+hash，账户及库存锁；成功扣、失败释放，重复返回原回执；历史标题成本不变。事实撤销记录反向事件，未消费扣回，已消费不足部分独立待抵扣，不成现金债务、不影响AI钱包，后续奖励按公示规则抵扣或申诉豁免（候选）。例获20兑15撤销20→可用0待抵扣15，后获10→待抵扣5；用户可查。禁止直接填余额。旧流水对账并保留历史承诺，异常待核验，不重复发或擅自扣回；旧榜不伪造归属。
## Owner及接口
挑战/榜单工作室配置周期、资格、目标、奖励、预算、匿名及展示，准入安全不可覆盖；星光规则/目录/流水/冲正/申诉，受控重算及补偿；指标区分报名、合规、完成、退出、待核验、兑换及冲正，不将时长增长归因活动。主动AI按BILL-D01扣个人Token，普通浏览/报名/兑换非AI免费，Owner专用AI只记量。
候选challenge_versions/participants/eligibility_events/leaderboard_projection/star_accounts/ledger/reward_versions/redemptions/correction_cases；/leaderboards/{id}/opt-in/out、/challenges/{id}/enroll/withdraw、/stars/ledger、/redemptions/quote/confirm。版本/预算/授权/幂等；最终ERD/OpenAPI待冻结。