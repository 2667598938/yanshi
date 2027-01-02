# 研时仓库对账 · 2027-01-01

冻结在 [ea47963322f49e3c3cf307558d047ae731fc024e](https://github.com/2667598938/yanshi/commit/ea47963322f49e3c3cf307558d047ae731fc024e)。本次两份报告建分支之前统计。docs/specification-baseline/management/STATUS.md 仍以 #441 的 2d191ee 为准，21 个问题的旧口径不能替代本次 30 个开放 issue。建议由 #473 维护人刷新。以下仅供总控逐项批准，无关闭、删除或合并授权。

## 开放问题逐项复核

A 可审议拆出已完成子项，B 仍需联验，P0 保留阻断，H 保留历史。未发现可凭现有证据直接关闭的整单。链接指向原讨论证据，测试数字为原记录，非本轮重跑。列出的合并 SHA 已核对 merged=true 且相对冻结主线 ahead=0。

|问题与证据|已在主线的相关提交|建议和剩余条件|
|---|---|---|
|[#501 [P0 人工权益退款待核] 已履约的旧人工单可能扣除后续会员，请总控协调 #449 / #452 的来源与切换顺序](https://github.com/2667598938/yanshi/issues/501#issuecomment-8260533245)|未核实完整合入|P0 #500 旧单 A 退款影响 B，待人工单与并发发放组合验证，禁止真实退款|
|[#493 [AI-1 后端验收] LiveKit 日志回调与 CPython 退出竞态导致环形收齐后 SIGABRT](https://github.com/2667598938/yanshi/issues/493#issuecomment-8260614476)|未核实完整合入|B 核 LiveKit 回调、SDK 关闭顺序和隔离运行日志|
|[#476 请总控裁决：#453 / #471 管理员发放请求标识的前后端切换顺序](https://github.com/2667598938/yanshi/issues/476#issuecomment-8258928048)|未核实完整合入|B 已有裁决和组合预检，等 #477/#484 与客户端请求标识对齐|
|[#475 [P1 AI 钱包待核] 发放失联回执跨页面恢复与账本来源校验](https://github.com/2667598938/yanshi/issues/475#issuecomment-8261435324)|未核实完整合入|B #485/#491 待跨页回执恢复与账源联验|
|[#471 [P1 会员调整待核] 后台直接续期需幂等回执与旧页面状态保护](https://github.com/2667598938/yanshi/issues/471#issuecomment-8265438350)|未核实完整合入|B #483/#484 需重放、旧页面冲突和续期联验|
|[#469 [P1 梦校轮播待核] 相册撤下图片后不得因新图加载失败继续展示旧图](https://github.com/2667598938/yanshi/issues/469#issuecomment-8256405740)|未核实完整合入|B #474 需撤图和加载失败浏览器复验|
|[#455 [P1 运营待核] 后台待审退款和营销领取不能被新记录挤出列表](https://github.com/2667598938/yanshi/issues/455#issuecomment-8260769925)|[#466 047801c552](https://github.com/2667598938/yanshi/commit/047801c552b740eb6a18ace7ba565947c67b7da6)|A CI 52999888077，后端待审计数和分页已入主线。等 #467/#462，#500/#501 待核状态不能漏计|
|[#454 [P1 审计待核] 营销领取/审核与分群写操作必须持久化审计](https://github.com/2667598938/yanshi/issues/454#issuecomment-8256189207)|[#465 d80550e41e](https://github.com/2667598938/yanshi/commit/d80550e41e1bdf30302e87bac25edeea10ec8ef6)|A 营销和分群事务审计，隔离 SQLite 39 项。#494 服务端请求关联未入主线|
|[#453 [P0 权益待核] 管理员赠送应支持业务幂等与独立审计](https://github.com/2667598938/yanshi/issues/453#issuecomment-8257689657)|未核实完整合入|P0 #477/#498 等重复赠送、授权 UUID 与审计联验|
|[#452 [P0 会员权益待核] 普通购买与赠送不得意外覆盖永久会员](https://github.com/2667598938/yanshi/issues/452#issuecomment-8260105701)|[#461 4ff5cc3253](https://github.com/2667598938/yanshi/commit/4ff5cc325337ead5e250614750b2f11b18f2bddb)|A 永久保护 CI 52978836973，SQLite 41、PG 23。历史期限归属另由 #500/#501 处理，拆分后复核|
|[#451 [P0 AI 凭据治理待核] 退役 BYOK 后停用历史密钥自动使用](https://github.com/2667598938/yanshi/issues/451#issuecomment-8256914024)|未核实完整合入|P0 #486/#489 需旧维护任务、历史凭据退役联验|
|[#450 [P0 AI 收费门禁待核] 商品可消费性、正式价目与供应商预算须一致](https://github.com/2667598938/yanshi/issues/450#issuecomment-8262722573)|未核实完整合入|P0 #490 CI 53014220027 候选结果未覆盖合并后钱包和价目联验|
|[#449 [P0 人工支付待核] 已确认实收订单不能无账务处置终止](https://github.com/2667598938/yanshi/issues/449#issuecomment-8258304039)|[#457 580b64a3bb](https://github.com/2667598938/yanshi/commit/580b64a3bb7c7772c83959e60f78d8b018a5620b) [#463 76b9fe4516](https://github.com/2667598938/yanshi/commit/76b9fe4516642880372352c7e8216787d44086df)|P0 总览计数、禁止直接终止和审计已有保护。#492/#499 凭证与退款及 #458/#464 页面、#501 仍缺|
|[#431 [发布配置] 25 人容量验收通过前保持 SFU 关闭](https://github.com/2667598938/yanshi/issues/431#issuecomment-8246284886)|未核实完整合入|B #459 开发报 113 单测与 1 回环，待 #460 配置和实际关闭核验|
|[#430 [附件回收] 保护同一账号其他设备尚未同步的错题图片](https://github.com/2667598938/yanshi/issues/430#issuecomment-8256851776)|[#438 46513afc26](https://github.com/2667598938/yanshi/commit/46513afc265f63122cdaf41521a6973dfedca234)|B 待绑定图片已有服务端保护，仍需 #456/#462 多设备回收重传|
|[#426 [P1 发布验收阻断][SFU-01] 25 人全互订复测未达到 1200 路，需独立容量验收](https://github.com/2667598938/yanshi/issues/426#issuecomment-8258570104)|未核实完整合入|P0 25 人全互通容量未签收，保持 SFU 关闭|
|[#367 [发布门禁 P1] Azure 发布前备份须核对实际数据库配置并拒绝缺库更新](https://github.com/2667598938/yanshi/issues/367#issuecomment-8242866615)|[#441 2d191ee5ba](https://github.com/2667598938/yanshi/commit/2d191ee5baf13b5acb5d7f47964f453e46969cea)|A 迁移前备份路径与失败恢复有模拟预检，真实部署与恢复演练另签|
|[#356 [P0 独立审查阻断] 附件回收与删除须保护所有业务有效引用](https://github.com/2667598938/yanshi/issues/356#issuecomment-8256852334)|[#434 1e39d99966](https://github.com/2667598938/yanshi/commit/1e39d9996617627f0642cf54a13fdd2fd38d1c30)|A 历史引用保护，d80550e4 上 SQLite 42 过、3 跳，PG 作业 164032616258，外部对象另验|
|[#343 [工程监督 P0] 补齐集成候选同 SHA 全量 CI 与合并门禁](https://github.com/2667598938/yanshi/issues/343#issuecomment-8263341921)|未核实完整合入|B #462 需当前集成 SHA 的独立全量 CI 与专项记录|
|[#328 [待核][REV-T06] 补齐附件存储与数据库提交中断的恢复验收](https://github.com/2667598938/yanshi/issues/328#issuecomment-8253154919)|[#440 1adecaf502](https://github.com/2667598938/yanshi/commit/1adecaf502975e79b63afa7c1e66c86c9ba08a18)|A CI 52953242000，附件 PUT/DELETE 中断回归，后端 1198 过 8 跳。七牛和未登记旧对象另验|
|[#319 [工程监督] 补齐 ROOM-09–12 任务台账与验收状态，避免开发进度漏记](https://github.com/2667598938/yanshi/issues/319#issuecomment-8249289379)|[#470 42bdc963b1](https://github.com/2667598938/yanshi/commit/42bdc963b137b827689c23f28660e63b19d9c3cc)|B 历史摘要 12/12，复核仅 9/12，ROOM-09–12 待同版重跑|
|[#234 折扣券升级兼容：旧版后台发出的券显示可用，结算返回 500](https://github.com/2667598938/yanshi/issues/234#issuecomment-8253808213)|[#444 4f36428daa](https://github.com/2667598938/yanshi/commit/4f36428daaddc4c40895390dd5ed27718b895a68)|A CI 52956865816，旧券不可用提示和结算回归。历史补偿与人工对账另签|
|[#199 SOC-D02 补齐房主转让的双方确认流程](https://github.com/2667598938/yanshi/issues/199#issuecomment-8203176025)|未核实完整合入|B #399 开发报前端 100、后端 12、浏览器 4，待 #482 重登和身份切换独审|
|[#197 游客数据验收：过期计时覆盖新会话，旧记录迁移失败后无法重试](https://github.com/2667598938/yanshi/issues/197#issuecomment-8256681950)|未核实完整合入|B d80550e4 有 IndexedDB 复测，待游客过期及迁移失败验收签收|
|[#196 主线集成验收：补齐引导、梦校和历史录分的缺失行为](https://github.com/2667598938/yanshi/issues/196#issuecomment-8256714020)|未核实完整合入|B d80550e4 有回环复测，待引导、梦校、录分逐项签收|
|[#27 [V-A] R1-01A 逐切片独立审计](https://github.com/2667598938/yanshi/issues/27#issuecomment-8215517266)|未核实完整合入|H 历史切片独审，#427 未合并，保留审计链|
|[#21 [R-02] R1-02 档案、目标及偏好研究](https://github.com/2667598938/yanshi/issues/21)|未核实完整合入|H 档案与偏好研究无结项评论，需研究交付证据|
|[#20 [R-B2] R1-01B2 Owner 独立身份研究](https://github.com/2667598938/yanshi/issues/20)|未核实完整合入|H Owner 独立身份研究无结项评论，需交付证据|
|[#19 [R-B1] R1-01B1 恢复及身份绑定研究](https://github.com/2667598938/yanshi/issues/19)|未核实完整合入|H 恢复与身份研究无结项评论，需交付证据|
|[#18 [R-HIST] 历史资产归档与远端核验](https://github.com/2667598938/yanshi/issues/18#issuecomment-7460536357)|未核实完整合入|H 43c2e7f0 历史检查点不代表远端资产核对完成|

## 开放 PR · 38 项

[总控接续说明](https://github.com/2667598938/yanshi/pull/433#issuecomment-8253995878) 指定 #456 接替 #433，两者重叠 7 文件。保留 #433 至 #456 合并且核完差异。#462 的共同祖先仍是 886d6b99，待 #456/#458/#464/#459/#467 集成后同步重验。#244 仅归档，禁止整理。基线落后不等同功能被替代。

Dependabot 三项均需刷新基线，未发现主线已包含目标版本的整单。#240 分支名 5.7.0 已旧，正文实际 vue-router 4.6.4 → 5.7.7，需大版本回归。#242 requirements.txt 的 fastapi、uvicorn、python-multipart、boto3 分别从 0.165.1、0.55.0、0.0.34、1.44.19 到 0.168.5、0.58.0、0.0.37、1.45.8。#243 锁文件与提案对照，Inter 5.3.0 → 5.3.2、pinia 4.1.0 → 4.1.1、vue 3.5.47 → 3.5.48、plugin-vue 6.1.1 → 6.1.2、prettier 3.10.2 → 3.10.3、vite 8.4.2 → 8.4.4。未据此判断上游最新版，先由机器人刷新并重跑。

|PR|head|共同祖先|文件数|处置|
|---|---|---|---|---|
|[#502 fix(营销): 兑换会员券时保护并发退款、续期和已核销结果](https://github.com/2667598938/yanshi/pull/502)|887a8b7d7162|4ff5cc3253|2|保留，按下表差距复验|
|[#500 fix(退款): 核对原会员期限归属，迟到退款不得扣减后续权益（#452）](https://github.com/2667598938/yanshi/pull/500)|8ba73b832e8b|4ff5cc3253|6|保留，按下表差距复验|
|[#499 feat(web): 人工实收独立录入、历史补录及已完成线下退款登记（#449）](https://github.com/2667598938/yanshi/pull/499)|806509a54564|047801c552|4|保留，按下表差距复验|
|[#498 feat(web): 赠送按授权 UUID 和商品版本提交，失联后回查原单（#453）](https://github.com/2667598938/yanshi/pull/498)|9ae522ac5347|047801c552|3|保留，按下表差距复验|
|[#497 fix(退款): 审核与结算前核验唯一原支付流水](https://github.com/2667598938/yanshi/pull/497)|8e39bff5567c|ea47963322|2|保留，按下表差距复验|
|[#496 fix(对账): 拒绝冲突退款金额与重复手续费汇总列](https://github.com/2667598938/yanshi/pull/496)|a31e497b687d|ea47963322|2|保留，按下表差距复验|
|[#495 fix(支付): 签名前校验金额与退款上限，保留注入的隔离客户端](https://github.com/2667598938/yanshi/pull/495)|767868abc01e|ea47963322|2|保留，按下表差距复验|
|[#494 feat(运营): 营销与分群审计按服务端请求标识追溯（#454）](https://github.com/2667598938/yanshi/pull/494)|35401c889ded|ea47963322|5|保留，按下表差距复验|
|[#492 feat(运营): 人工收款凭证与未履约线下全退登记（#449）](https://github.com/2667598938/yanshi/pull/492)|a29ebc866fab|ea47963322|14|保留，按下表差距复验|
|[#491 fix(钱包): 管理员丢回执恢复与来源独立核验 (#475)](https://github.com/2667598938/yanshi/pull/491)|ebd6cde4bfce|ea47963322|8|保留，按下表差距复验|
|[#490 fix(AI): 收费模式按正式价目和供应商预算拦截不可用模型及商品 (#450)](https://github.com/2667598938/yanshi/pull/490)|2727a80be5ff|ea47963322|11|保留，按下表差距复验|
|[#489 fix(web): 展示个人密钥入口停用状态并回归目录离线场景（#451）](https://github.com/2667598938/yanshi/pull/489)|00adcda3424f|047801c552|2|保留，按下表差距复验|
|[#488 perf(学习): 由数据库筛选有效时间节点，避免读取全部学习正文](https://github.com/2667598938/yanshi/pull/488)|be1c86ef6be0|4ff5cc3253|2|保留，按下表差距复验|
|[#487 fix(web): 钱包摘要无效时阻止降级到未报价请求（#450）](https://github.com/2667598938/yanshi/pull/487)|998a70ee23bf|047801c552|6|保留，按下表差距复验|
|[#486 fix(AI): 仅本人可见历史凭据退役状态并清理个人目录缓存 (#451)](https://github.com/2667598938/yanshi/pull/486)|0775f7ac7f8f|ea47963322|6|保留，按下表差距复验|
|[#485 fix(web): 在同一管理员会话切换面板后恢复待确认的测试额度发放（#475）](https://github.com/2667598938/yanshi/pull/485)|e9a2f6ce40c6|047801c552|6|保留，按下表差距复验|
|[#484 fix(会员): 管理员续期绑定授权回执并拒绝旧页面覆盖 (#471)](https://github.com/2667598938/yanshi/pull/484)|3749517a5ac1|ea47963322|8|保留，按下表差距复验|
|[#483 fix(web): 续期前核对会员期限并防止重复提交（#471）](https://github.com/2667598938/yanshi/pull/483)|4f48653a8ed7|047801c552|3|保留，按下表差距复验|
|[#482 test(房间): 转让重登时核对会话、身份和房间码归属（#199）](https://github.com/2667598938/yanshi/pull/482)|91d846ccee87|4ff5cc3253|1|保留，按下表差距复验|
|[#481 test(计时): 验证旧标签干扰后接管结算及游客隔离（#197）](https://github.com/2667598938/yanshi/pull/481)|cde6188e8043|4ff5cc3253|1|保留，按下表差距复验|
|[#480 docs(platform): 统一阿里云与 Azure 发布目标，补齐上线、恢复和回滚清单](https://github.com/2667598938/yanshi/pull/480)|c4ec44897c61|4ff5cc3253|5|保留，按下表差距复验|
|[#479 fix(学习): 未设置个人考试日期时阻止模板生成虚假节点（#196）](https://github.com/2667598938/yanshi/pull/479)|eb1e4b4722ce|4ff5cc3253|2|保留，按下表差距复验|
|[#478 docs(deploy): 修正 systemd 备选方案、持久图片及迁移前备份说明](https://github.com/2667598938/yanshi/pull/478)|c0257599df3c|4ff5cc3253|1|保留，按下表差距复验|
|[#477 fix(权益): 管理员商品赠送按业务请求去重并独立审计（#453）](https://github.com/2667598938/yanshi/pull/477)|8b67c8df17e0|ea47963322|10|保留，按下表差距复验|
|[#474 fix(web): 梦校相册撤图后移除失效照片并保留有效过渡（#469）](https://github.com/2667598938/yanshi/pull/474)|a261a6d494df|047801c552|2|保留，按下表差距复验|
|[#473 docs(platform): 更新 42bdc96 的下午草稿依赖与开放议题快照](https://github.com/2667598938/yanshi/pull/473)|c8022ff37261|ea47963322|1|状态维护|
|[#467 fix(运营): 退款与活动待审显示真实数量并可翻页（#455）](https://github.com/2667598938/yanshi/pull/467)|662c64bf6c7b|ea47963322|5|保留，按下表差距复验|
|[#464 fix(运营): 已确认收款后移除直接驳回与关闭入口（#449）](https://github.com/2667598938/yanshi/pull/464)|cfbf4d98b524|ea47963322|2|保留，按下表差距复验|
|[#462 test(ci): 严格验收错题恢复、SFU 关闭、运营待办及退款和营销分页](https://github.com/2667598938/yanshi/pull/462)|0aace49e3bd2|886d6b99f7|5|等集成|
|[#460 docs: 发布配置样例保持 SFU 关闭并补充检查步骤（#431）](https://github.com/2667598938/yanshi/pull/460)|2905bf8a5622|4ff5cc3253|1|保留，按下表差距复验|
|[#459 fix(web): 服务未部署时停用历史 SFU 房间入口和邀请（#431）](https://github.com/2667598938/yanshi/pull/459)|03469f075b03|ea47963322|5|保留，按下表差距复验|
|[#458 fix(运营): 驾驶舱显示待履约订单并直达筛选（#449）](https://github.com/2667598938/yanshi/pull/458)|0806d2a32c3e|ea47963322|2|保留，按下表差距复验|
|[#456 fix(web): 跨设备回收后恢复错题原图，兼容待绑定保护与同号重登（#430）](https://github.com/2667598938/yanshi/pull/456)|1adaa50a0113|ea47963322|9|接续 #433|
|[#433 fix(sync): 跨设备回收后自动补传待绑定的错题原图（#430）](https://github.com/2667598938/yanshi/pull/433)|33446b8eafd4|df91dd29a8|9|等 #456|
|[#244 feat: 重整研时仓库，改版考研学习台与任务、错题、真题和房主交接流程](https://github.com/2667598938/yanshi/pull/244)|c4880a16d330|未取|1484|只读|
|[#243 chore(deps): bump the web-minor group across 1 directory with 6 updates](https://github.com/2667598938/yanshi/pull/243)|22984063610d|89aee4c75d|2|刷新依赖|
|[#242 chore(deps): bump the python-minor group across 1 directory with 4 updates](https://github.com/2667598938/yanshi/pull/242)|71f2bb734b3d|2b65c39a3b|1|刷新依赖|
|[#240 chore(deps): bump vue-router from 4.6.4 to 5.7.7 in /web](https://github.com/2667598938/yanshi/pull/240)|47e2f7423b7c|2b65c39a3b|2|刷新依赖|

## 远端分支 · 109 项

差值为相对冻结 main 独有提交数 / 缺少主线提交数。25 个非 main、无开放 PR 的可达 tip 列 C 候选，需总控确认保护规则、长期用途、关联工作树和归档需求。独有提交非零一律保留，包含可能 squash 的分支。glm-c5 比较未返回，禁止推断已合并。

|分支|tip|差值|处置|
|---|---|---|---|
|ai2/backend-234|7a1f7e7cef28335d2758b635bb2c3f43b541acdc|0/26|C 待批|
|ai2/backend-328|48835358a9b811acaf082d90582a910abf023ad5|0/31|C 待批|
|ai2/backend-356|eb98986a4e7b1fa1c04da7436208c7c1863b6fdb|0/36|C 待批|
|ai2/backend-430|e782b9bb1f57f9c1ddd99acde4a0495a4c6547f5|0/42|C 待批|
|ai3/web-237|511c3ad8108d95c882515842f1676cc3a958b9b9|0/77|C 待批|
|ai3/web-238|390eca6d9f4827835110bc128f7cf62d69a48c8d|0/52|C 待批|
|ai3/web-322|46620d72efeb1f2b1cc67c3f3c6b529f6b42b0c2|0/90|C 待批|
|ai3/web-331|bd30cf29a33d9e07470f8dd7594a3d84be380aa0|0/91|C 待批|
|ai3/web-354|cf9442f290cf5c186411925cca37bbda3283de3c|0/91|C 待批|
|ai3/web-355|fd090744047678ae59442aa3c8341a00830a5d0a|0/90|C 待批|
|ai4/docs-archive-map|558927071c59221dbbd565d30392ca2832e9c49a|0/84|C 待批|
|ai4/docs-reference-integrity|5d548f0fc30637ebf3c042dfc6c39129fbd930c1|0/49|C 待批|
|audit/continuous|1f1136ecfccb9f5fd594ba044b5dcb4c4ab04fb1|78/854|保留|
|audit/personal-ai-governance-20261205|4e243d10deac4d4c8afc57e4bfbcbdbe1abe9769|26/854|保留|
|backend/confirmed-queue-449|35e76510276778fd53c82f6436be964c1321ed1a|0/22|C 待批|
|backend/confirmed-state-449|ceefe82f5610c70d4137029af2e7ca987de5f7cd|0/18|C 待批|
|backend/coupon-membership-lock|887a8b7d71622679107b5c89af7f9c0fc828432b|1/9|保留 #502|
|backend/credit-gate-450|2727a80be5ffcab03a703ccf85ff03e90a3caddf|8/0|保留 #490|
|backend/exam-anchor-196|eb1e4b4722ce37cf02ba5675271314a77f2c04c7|2/9|保留 #479|
|backend/gift-453|8b67c8df17e09486f7c81348baba5bc578ed31b7|8/0|保留 #477|
|backend/guest-recovery-197|cde6188e804309cdfb2f8c3bc1cb070e04d5a3a6|2/9|保留 #481|
|backend/manual-receipts-449|a29ebc866fab18e2b3f934cc2a06016b2d48f165|4/0|保留 #492|
|backend/marketing-audit-454|31cfd25f3f807d057a1baaa153be34af8c9364ec|0/14|C 待批|
|backend/marketing-audit-request-454|35401c889ded86ad0657e266f2d06d6ad1ebf924|3/0|保留 #494|
|backend/merchant-bill-consistency|a31e497b687d97ec8d7070464d26b11661e7b418|3/0|保留 #496|
|backend/payment-outbound-guards|767868abc01e13bf011a7498064e8395be1d2e68|3/0|保留 #495|
|backend/pending-pages-455|0921555066fa76608a32d4a0913ad4b2cf2e15a2|0/7|C 待批|
|backend/permanent-452|69c27d9c079cd157aec8a2d8bd4c9b1f48a0156c|0/10|C 待批|
|backend/refund-membership-452|8ba73b832e8bde1b179adb8cd73c69e0a29b07a2|2/9|保留 #500|
|backend/refund-original-payment|8e39bff5567ce932531d89138ef57f512c3061cc|3/0|保留 #497|
|backend/renewal-471|3749517a5ac1418120b793a967e1492c31046e86|7/0|保留 #484|
|backend/retire-byok-451|0775f7ac7f8f63dcfff1dfcee02c9f06872b0093|6/0|保留 #486|
|backend/systemd-deployment-doc|c0257599df3c4275345069ec56a1469f8714d32c|3/9|保留 #478|
|backend/time-node-query|be1c86ef6be02e4d629cf650690dbaadd0a9a135|2/9|保留 #488|
|backend/transfer-relogin-199|91d846ccee8706def24080732809b9892b53b770|2/9|保留 #482|
|backend/wallet-source-475|ebd6cde4bfce8c5151dd1e5e01eaecfe2e7acf87|7/0|保留 #491|
|business/a1-identity-schema|8a15ed8310c99f72d30c64e59da6f06bfc542182|5/853|保留|
|business/r1-identity-integration|70a64119dbf37a047831b2db5c02a12313c6acc6|0/770|C 待批|
|chore/engineering-no-ci|c87e1958662e7c070beb063f8cac33c891d68cc8|5/610|保留|
|chore/repository-organization-20261206|56187276f23ce89402e6c6de2816172ddd590f8a|1/854|保留|
|codex/yanshi-ai-gateway|c9070f7b5f34db5d701a66faf51bd711c2695ede|7/854|保留|
|dependabot/github_actions/actions/setup-node-7.2.0|889fec7db54d17dfc2d1e0b6603d17bf4137a4de|1/441|保留|
|dependabot/npm_and_yarn/web/vue-router-5.7.0|47e2f7423b7cb9f0053e8b4af16ac99944a80aa0|1/95|保留 #240|
|dependabot/npm_and_yarn/web/web-minor-10caea8efc|22984063610d14dc6f928bb4f13d582bcc731500|1/392|保留 #243|
|dependabot/pip/server/python-minor-efac3621cc|71f2bb734b3db5678c700505dd8837c6f2fe204c|1/95|保留 #242|
|design/unbound-ai-2d-approved-20261209|cae2f003a1f519c902b1d672d676023cf3ba72fb|2/394|保留|
|design/unbound-home-v3-approved-20261209|8e6f90a3a103f0f0174c4b7083885c2465ef6c8c|55/405|保留|
|design/unbound-login-v4-approved-20261209|8c0c7875046bea28c78391e9dcc33eba422f8bb4|53/405|保留|
|design/unbound-space-r1-approved-20261209|f000dbb1b095ef2f872e5cb24607e4ebc503c511|54/405|保留|
|dev-r1-01a-a1|0335dfd46add0638c3ea3ec4d58de38c34ac391c|14/885|保留|
|docs/dec31-issue-index|980182a92248d66864dec97e67b1fd860b340253|0/1|C 待批|
|docs/sfu-disabled-431|2905bf8a5622c39a325d44ca4b311970303ac59a|5/9|保留 #460|
|feat/manual-paper-score-retakes-20261207|129c66bd031e1f71a7d07bf8a0d578f2ffc81d89|4/610|保留|
|feat/me-achievement-wall|caa509e921e071d6bf28f5706c5544162b1552a2|2/392|保留|
|feat/unbound-focus-r3-integration-20261209|88653964b6f68f3b58a4c485c4cfe3c771303768|53/405|保留|
|fix/deployed-online-loop|09fa13742db762226745e3e728edad98cfb5c9fb|41/854|保留|
|fix/engineering-review-2026-11-12|70af06747cae7d8d3467ae1148a24c2b9feee55c|4/925|保留|
|fix/live-room-time-node|f231999c07dacd57e6d8ab1e94afe3a5b5ea125c|1/924|保留|
|fix/mistake-upload-recovery-430|33446b8eafd49dd6ca8383f2aa02c126a5cb20bd|2/93|保留 #433|
|fix/onboarding-retain-help-20261207|b18f22b0872e23ca31ab665975b89b3b2afade92|2/609|保留|
|fix/study-goal-unknown-20261207|ee860ce255a04129b25a8b028857e7742159a109|2/609|保留|
|glm-c5|ff39e8f5e89a2403062ce524349df6b458480a8a|?/?|保留|
|integration/backlog-batch1|fd5132e4969975af2efd1b6d9be9174476ba14b1|11/603|保留|
|integration/backlog-batch2|62c98229bf7d0eab6ae06e2e5695848cb4686074|8/593|保留|
|integration/backlog-batchD|d570d06a0a78106e8b1aeca7ac06ee78f7df6e00|3/586|保留|
|main|ea47963322f49e3c3cf307558d047ae731fc024e|0/0|保护|
|platform/azure-backup-367|ed6c6325b5e16410a498a2b1a4f1e2f5befc47da|0/62|C 待批|
|platform/browser-release-regressions|0aace49e3bd2ca0a7d32cba292ee2c1501860226|5/53|保留 #462|
|platform/legacy-cleanup|ef96326b04a36ca34e86076b633e156b63130309|0/57|C 待批|
|platform/main-full-ci|3f780ada9a725a391ddd1397be659d6f841e8530|0/65|C 待批|
|platform/parallel-queue|c5c1f1b02dd7c75d74081e9cd9d15f6140d6296a|0/68|C 待批|
|platform/pr-244-assessment|1e6612f17940baf421c4331e80dd5e009878bff7|0/54|C 待批|
|platform/release-checklist|c4ec44897c619531b6d36292b73d22fc8ac6af76|4/9|保留 #480|
|platform/status-42bdc96|c8022ff372616818a05a37c157123220165fd5b1|12/0|保留 #473|
|rebuild/r1-00-foundation|b0d6890084e7aafdd37fdee7c362078150bdc97a|12/885|保留|
|redesign-ui-all|4ef8493785a216a340a9d9bf179857a8ad603178|4/921|保留|
|refactor/yanshi-modules-20261226|c4880a16d330eff3a030e39b9fb836cfffd25fec|241/392|保留 #244|
|release/aliyun-unbound-integration|73d1a3a8777206b36a0f4af1fafb3ab5ac1f9310|7/393|保留|
|review/yanshi-ai-receipt-20261212|0722af9b0fe23b54ffb787926a3d9858e15ddaad|5/392|保留|
|review/yanshi-dev-20261212|f778c5caa5facbd83a087724938d2beb121bf4ac|2/392|保留|
|review/yanshi-extras-20261212|f07604e28388bbe982323073aac00fa799fd7544|3/392|保留|
|review/yanshi-focus-session-20261212|c0bfff9c425a4fc28d894793a5123146b6ca59f6|10/392|保留|
|review/yanshi-guest-migration-20261212|4b9cb1d56879118e3831b8e754716f356a27a7b2|11/392|保留|
|review/yanshi-manual-coupon-20261212|bf11453b745250df9af8fd2da0fd942212fa503d|9/392|保留|
|review/yanshi-manual-refund-20261212|ce0173b891e9acc798feb57c6e3e65af7b1e99f2|8/392|保留|
|review/yanshi-mobile-fit-20261212|0fb4da41a97b8a457e907e0101f81b5b0265f262|12/392|保留|
|review/yanshi-proof-privacy-20261212|a8a4c23aab5ad4319a29e9134788130eb2d61f24|6/392|保留|
|review/yanshi-qq-registration-20261212|8589308188324fb6b6bba083d3d15eeec86091f7|7/392|保留|
|test/four-codex-identity-capacity-runner-004|507ba92291b3aa4eb449fe266d62c550a2a39678|0/832|C 待批|
|trae/agent-2IkBbv|6da7d2559445247756f903561b4911e2d8145e4f|4/854|保留|
|trae/agent-8jRqqO|3a1271d5c44e06abd941732afcf079d651c2fe87|1/854|保留|
|trae/agent-BtBnM5|0fac0c046ccaf1de4b0b1653abaaf39eed0a9dbd|1/1007|保留|
|trae/agent-IJaHCl|13017a84835be9fd2bf9148758278804a46145b8|1/854|保留|
|trae/agent-gwL3aE|bdbe57f21c549b5c6b905f407e7cb7aa2b352a2e|1/854|保留|
|trae/agent-l9Eniv|f21ba1809209865fab7cf0d6ac7c5d77d1fb1df6|1/854|保留|
|trae/agent-mddbiO|3024f130b61f592738ea6ec4b97732fccc65dca6|1/861|保留|
|ui-stats-crud|63abb62460031e04b10badd0015e72d1d55d6baf|1/920|保留|
|web/ai-access-450|998a70ee23bf6e9b86fe0d6679aecf03061a06a5|4/6|保留 #487|
|web/ai-access-451|00adcda3424f4d7af562c227ae61b93d7ef073b9|5/6|保留 #489|
|web/confirmed-queue-449|0806d2a32c3ed9bba068b3a784311327bb21aca4|7/0|保留 #458|
|web/confirmed-state-449|cfbf4d98b52440e362a5ae44acffd1fb984d93da|8/0|保留 #464|
|web/gift-receipt-453|9ae522ac534705533b76e36be7274b1164c89329|3/6|保留 #498|
|web/manual-evidence-449|806509a5456403bff5dda3e7d96ae8a9ab4d6864|2/6|保留 #499|
|web/mistake-originals-430|1adaa50a01134424a325acb07422c7c29343c4e9|9/0|保留 #456|
|web/pending-pages-455|662c64bf6c7ba6bf6d58402dee7c3d70ff9913d8|6/0|保留 #467|
|web/sfu-disabled-431|03469f075b03b4b333e6a433612eebee484dbe5d|9/0|保留 #459|
|web/vip-renewal-471|4f48653a8ed775111156990076cff00ade3f5761|5/6|保留 #483|
|web/wallet-grant-475|e9a2f6ce40c605bf9eaddac1ef7a3d2def0f9c3b|4/6|保留 #485|
|web/withdrawn-school-photo-469|a261a6d494df413b5e8ea30e5442e682a23c39c3|5/6|保留 #474|

## 只读复核命令

在完整克隆中先重取清单。若 tip 变化，原处置建议失效。按 PR 核对实际合并提交、候选测试与评论，不能用今天的绿灯代替当时证据。

```bash
git fetch origin '+refs/heads/*:refs/remotes/origin/*'
gh issue list --state open --limit 1000
gh pr list --state open --limit 1000 --json number,headRefName,headRefOid
gh api --paginate repos/2667598938/yanshi/branches --jq '.[]|[.name,.commit.sha,.protected]|@tsv'
git branch -r --merged origin/main
git rev-list --left-right --count origin/glm-c5...origin/main
git merge-base origin/main origin/platform/browser-release-regressions
gh pr diff 433 --name-only
gh pr diff 456 --name-only
for n in 240 242 243; do gh pr diff "$n" | grep -E '^[-+].*(version|==|vue-router|vite|pinia)' | head -60; done
for n in 434 438 440 441 444 457 461 463 465 466 470; do
  merge=$(gh pr view "$n" --json mergeCommit --jq .mergeCommit.oid)
  git merge-base --is-ancestor "$merge" origin/main && git show -s --oneline "$merge"
  gh run list --commit "$(gh pr view "$n" --json headRefOid --jq .headRefOid)" --limit 20
done
for n in 234 328 356 449 452 454 455; do gh issue view "$n" --comments; done
```

