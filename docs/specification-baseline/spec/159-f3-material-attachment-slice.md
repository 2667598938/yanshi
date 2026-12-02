# 资料PDF与附件切片
依据远程F2 71/75、SM15–20、TX05/06及本地M04/M07；仅候选。所有锁/约束、业务验收尚未执行。
| 合同 | 场景 | 权威 | 事务及守卫 | 事件边界 | 负例 |
| --- | --- | --- | --- | --- | --- |
| MAT14-01 | 上传、扫描与引用 | upload_intents→objects→object_references | 先受权用途及容量预占；实际bytes/hash/MIME由存储和扫描证据确定，complete非ready；扫描结果版本固定，未ready不可引用给模型/下载；失败清理可重试但不重复收费。 | AttachmentReady仅实际扫描成功 | 伪MIME/摘要、超限、旧扫描结果、无授权对象拒绝 |
| MAT14-02 | 版本化资料 | materials→material_versions | 私人/共享/公开及引用权限分开；kind与内容互斥；外链仅登记，不自动访问不可信URL；内容替换追加版本，历史批注仍固定旧版。 | 版本更新只刷新资料投影 | 跨主体对象未授权拒绝；旧内容版本不被替换 |
| MAT14-03 | PDF提取与定位 | material_extraction_versions→material_annotations.locator | M07固定源material_version、源摘要、extractor/normalization版本；ready需要真实提取摘要及授权派生对象。页号从1开始；文本offset为每页规范化Unicode码点半开区间；rect用旋转归一后页面坐标，x+w/y+h≤1。未知提取显示text_unavailable，不调用外部模型兜底。 | 提取就绪不代表当前可读 | 提取版本不匹配、offset越界、rect越界、页超界拒绝；旧定位不得自动迁移 |
| MAT14-04 | 书签、批注与阅读位置 | material_annotations / reading_positions | 先授权资料版本，再授权本人批注或共享作者范围；书签候选复用annotation.kind=bookmark，locator同注册结构；阅读位置仅本人版本和显式CAS，非时长事实。 | MaterialBookmarkCreated仅真实书签记录 | 撤权后旧书签可留受限元数据但不返回正文；阅读位置不产生有效时长 |
| MAT14-05 | 授权读取与AI外发 | object_references→download_grants / context grant | 当前业务引用、对象ready、主体/权限epoch及用途均满足才允许读取；派生提取继承源权限；外发另核recipient/version/purpose/fields；下载短期凭证不得作为模型工具返回。 | 撤权同步优先于投影清理 | 撤权后旧缓存/下载链接不继续授权；外部传输同意不能反向授权私密读取 |
| MAT14-06 | 摘录、制卡、删除 | material_versions / cloze_versions / data_requests | 摘录仅受权选区，不泄露物理路径；制卡草稿绑定来源版本，确认后写本人卡片；删除源后清理索引/摘要/派生缓存，保留法律允许最小证据，不伪造不存在原文。 | 正式卡片发布与复习事实分离 | 源撤权、版本漂移后拒绝草稿确认或重预览；删除传播未完成不得宣称完成 |
