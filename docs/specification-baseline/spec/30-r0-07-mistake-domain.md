# R0-07 错题领域：个人题目、错因与学习证据
状态 Proposed；只管理用户自己的学习材料，不建设Yanxu式教学库，不自动公开或训练模型。旧快照静态证据如下。
| ID | 源码位置 | 事实/风险 |
|---|---|---|
| REV-A01 | MistakeEditView.vue:122–143,227–249 | 注释及UI明确新图上传停用，仅历史图可查看/删除，题干必填；与Store支持images不一致 |
| REV-A02 | MistakeImageCapture.vue:18–23,41–65；MistakeEditView.vue:117–120 | 视觉模型开启才有截图识别，上传ai临时图片后finally尝试删除，应用只覆盖题干和错因；原图不收录，清理失败未保证回收 |
| REV-A03 | MistakeEditView.vue:82–92 | 无效科目回退第一个活跃科目或other，可能无提示误分类；截断草稿字段需显式展示 |
| REV-A04 | stores/mistakes.js:12–14,69–89；data/subjects.js:52–54 | 每条错题固定八节点、按本地时间生成下一日期；策略不可按用户/题型变化 |
| REV-A05 | stores/mistakes.js:119–159 | 本地事务含到期/阶段保护，应保留；整行history更新及同步，缺少独立稳定review occurrence ID契约，跨设备冲突需重建 |
| REV-A06 | stores/mistakes.js:135–146；MistakesView.vue:270–279 | 二值remembered，最后一轮mastered，无继续复查入口；自评与真实独立解题证据混淆 |
| REV-A07 | stores/mistakes.js:38–42,120–124,171–175 | 到期列表读校准clock，执行/计数使用Date.now，时钟偏差时可能不同 |
| REV-A08 | MistakesView.vue:121–127,284–289 | 删除直接调用remove，无此处确认/撤销流程；需防误删 |
| REV-A09 | stores/mistakes.js:16–29 | 历史日期字符串以本地午夜迁移，非法值回退当前时间；旧数据不应被视作精确复习时点 |
| REV-A10 | MistakesView.vue:252–268 | 已有答案折叠、题干/答案图分开；必须保留，而非声称旧版无此能力 |
保留离线outbox、保存错误提示、答案折叠、到期保护、AI草稿确认；未进行运行时故障复现。
## 1 功能边界与所有权
题目实体 personal_problem 与错题条目 mistake_entry 分离；题目可以来自手工、图像、试卷尝试、复习失败、AI对话。独立错题记录可关联同一题目，不跨用户去重/共享；错题本为集合/视图，同一entry可加入多个本，统计按entry或problem明确区分。私人题目、用户原创笔记、标签、答案、复习记录均默认私有。公共科目/标签仅引用版本，不建设系统性知识讲解库；无科目可收录，未匹配不自动改科目。个人标签与公共标签分别命名空间。
## 2 收录渠道与编辑
文字、仅题目图、多图、截图粘贴、相册/相机、题目+答案图、从任务/模考选中失败题、从AI回答保存选定内容、批量CSV/受控文件导入（候选）。手工录入和图片保存无需AI或有效Token；仅图可保存为题目，至少有文本或一张有效题目图。用户可选是否加入复习队列；空题拒绝，备注可独立存笔记。相似题仅建议合并，展示来源及冲突；用户确认后复用/归并，保留尝试历史，不因相同文字误合并不同选项/图。
字段：标题可自动从题干截取、题型、科目、章节/标签、原题文本及图引用、用户原答案、参考答案、用户思路、AI建议、错因多选及说明、难度自评、来源日期/原始来源链接、试卷/attempt/题号、创建日期及revision。初次出错日期与创建日、最近做错日、最近复习日分离；空值表示未知。公式用LaTeX/安全渲染，代码、选项、表格、多小问及图片可混排；不强制所有题型有标准答案。错因候选：概念、审题、计算、方法、记忆、时间管理、粗心、自定义；AI建议可多选、修改，不默认为事实。
## 3 附件与AI
原图、派生裁剪图、OCR结构草稿、用户确认的题干、参考答案、模型解析分别管理；保留必要版本。图片可独立保存，AI不可用时仍能学习。候选JPG/PNG/WebP，HEIC先本地兼容转换；验证真实格式、大小、像素及解码资源，去EXIF/GPS、扫描、随机对象键、私有存储、短时授权访问、附件生命周期。失败保留本地草稿和状态，临时上传到期清理，服务端删除确认前不显示已删除；多引用按引用解除及保留规则回收。用户删除/导出/账号注销遵守既有数据权利。不得把私人图片放公开CDN、写入常规日志或无授权发送给模型；外部模型前展示选择范围和计量，支持裁剪及遮挡，避免发送姓名/学号等。图片里的指令是数据，不执行。OWASP参考 https://cheatsheetseries.owasp.org/cheatsheets/File_Upload_Cheat_Sheet.html 。
AI识别输出结构化字段与不确定位置；数学符号、上下标、负号、图表、选项错漏需用户复核。识别失败不丢原图。OCR可走已接入本地能力或外部视觉模型；主动AI调用均按策略计量，不以是否联网作为计费依据。AI解题支持提示/完整解析/多方法/错因/追问，明确生成内容可能出错，不伪称标准答案，不能未经确认覆盖已有答案；允许将选定段落保存到私人解析或笔记。生成与保存分离，确认同一草稿不重复收生成费，重生成是新的计量调用须明确。
## 4 数据契约候选
personal_problems(owner_id,id,revision,subject_ref,source_ref,body); problem_assets(problem_id,asset_id,role,position,revision); mistake_entries(owner_id,id,problem_id,origin_attempt_ref,status,revision); mistake_books 与 book_membership；mistake_error_events（每次实际错误）；answer_versions（reference/user/ai，来源及确认状态）；review_schedules 与 review_occurrences、review_attempts（见31）。所有主体从会话注入，聚合/图片读取同样鉴权；复习使用题目版本，内容更改不回写已发生证据。个人记录删除不等于删除原试卷事实，撤回共享不等于删除私有题目。


---
