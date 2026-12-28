# 研时现有实现与开源组件核对

2026-12-28 对应业务候选 `47171e0`。先在交接表查同一编号、现有入口和回归用例。缺少部分行为时才评估新依赖。以下 GitHub 项目均核对过版本说明、仓库活跃状态及许可信息。试验只读本地产生的合成数据，不向上游传文件。正式构建、锁文件和业务开关未变。

## 可以直接沿用的代码

| 需求 | 已有入口 | 复用边界 |
| --- | --- | --- |
| 断网草稿、发件箱 | [Dexie 4.4.7](https://github.com/dexie/Dexie.js/tree/v4.4.7)，Apache-2.0，已安装。[本地库](../../web/src/platform/db/index.js)与[同步服务](../../web/src/platform/sync/engine.js) | 已用同一读写事务更新记录、outbox 和同步元数据。继续用已有事务，按记录与命令号回查异端修订，旧端冲突保留输入。退款、付款等未知状态不接通用自动重试。 |
| 固定与自定义间隔、暂停与恢复 | [排程服务](../../server/app/modules/study/services/repetition.py)及[卡片复习](../../server/app/modules/study/services/card_review.py) | 固定八轮、显式选择、旧端兼容、当前周期和幂等规则已有实现。可参考 [py-fsrs 6.3.4](https://github.com/open-spaced-repetition/py-fsrs/tree/v6.3.4)，MIT。其四级评分和记忆模型需要历史评分语义，当前的记住与否不能无损映射四级。先用合成历史离线比较到期分布，不改用户排程，不引入第二套线上决策。 |
| PDF 正文与版面 | [资料解析](../../server/app/modules/study/services/pdf_text.py)和 [AI 文档](../../server/app/modules/ai/services/ai_documents.py)共用 PyMuPDF 1.28.2 | [上游](https://github.com/pymupdf/PyMuPDF/tree/1.28.2)与安装包写明 AGPL-3.0 或 Artifex 商业许可。本仓库 [LICENSE](../../LICENSE) 为专有条款。需核对应有的许可依据和实际使用、分发方式，现有材料不能判断商业授权状态。即使增加前端阅读库，也还需核实后端两处使用。 |

## 同一合成件的对比

用同一份五页 PDF，第一页只有栅格图，其余各页尺寸 600 × 720，旋转 0、90、180、270 度。按顺序在 (42,50)、(320,50)、(42,134)、(42,180) 写入 Left column、Right column、Second line 和中文“研时复习”。校验文本、旋转后坐标、无文字层处理。单个样本仅能筛出差异，不能代表复杂试卷、OCR 或真机渲染。

| 实测版本 | 观察结果 | 决定 |
| --- | --- | --- |
| 现有 PyMuPDF 1.28.2 | 图页无文本，四个方向每页四行，保留插入顺序 | 作为本次兼容性参照，继续核对授权 |
| [Mozilla PDF.js 6.5.438](https://github.com/mozilla/pdf.js/tree/v6.5.438)，Apache-2.0 | Node 24.22.3，离线 CMap 和标准字体。getTextContent 取四段文本均一致，getViewport 转换后 16 个文字起点均在视口内。270 度首两点为 (50,558) 和 (50,280)，图页为空。独立 npm audit 未报已知漏洞 | 优先试用作授权原件的本地预览和选区对照。未测浏览器 Worker、整行框精度和大页内存。不可凭文字起点替代服务器持久化的行框，更不能向无原件权限的客户端下发文件 |
| [pdfplumber 0.11.11](https://github.com/jsvine/pdfplumber/tree/v0.11.11)，MIT | 字符流可读，默认 extract_text 在 180 度输出“习复时研”，90 和 270 度顺序也改变。隔离依赖审计报 Pillow 13.0.0 的 CVE-2026-137940，此依赖未进入研时锁文件 | 不直接替换。若后续继续评估，先审计修复版本并核跨栏顺序 |
| [pypdfium2 5.16.1](https://github.com/pypdfium2-team/pypdfium2/tree/5.16.1)，绑定层 Apache-2.0 或 BSD-3-Clause，另核打包依赖许可 | get_text_bounded 在 90 度交换末两段，在 180 度左右栏反序 | 不能直接复用作现有正文偏移的来源 |

## 接入和回退

优先在隔离副本把新解析结果和旧版本逐页对比，包含中文字体、双栏、扫描混排、超限页、旧版无框及跨页批注。要求版本、文本偏移和账号归属保持可验证。发现差异时保留当前文本和批注，禁用新预览路径即可，不重写旧资料。评估依赖时保留版本、来源、许可及通知义务、传递依赖、构建开销、审计结果与回退步骤。未开展向第三方服务上传、采购或真实业务试用。

## 额度恢复后的依赖与声明核对

模考沿用既有 `GET /v3/strict-exams/latest`、倒计时和 Dexie 候选稿。AI 任务导入与撤销沿用现有回执接口和 `waitForSync` / `syncNow`。两处均沿用现有的账号隔离机制，无新增依赖。

| 现有依赖 | 仓库和许可证 | 2026-12-28 读取的 Star / 最近提交（UTC） | 下载统计（全版本） |
| --- | --- | --- | --- |
| Dexie 4.4.7 | [GitHub](https://github.com/dexie/Dexie.js) · Apache-2.0 | 14,729 / 2026-12-08 22:21:27Z（`c293506`） | npm 15,504,748 次，2026-11-28 至 2026-12-27。[npm](https://api.npmjs.org/downloads/point/2026-11-28:2026-12-27/dexie) |
| LiveKit Client SDK 2.26.3 | [GitHub](https://github.com/livekit/client-sdk-js) · Apache-2.0 | 671 / 2026-12-21 14:32:09Z（`e2af19f`） | npm 38,399,536 次，2026-11-28 至 2026-12-27。[npm](https://api.npmjs.org/downloads/point/2026-11-28:2026-12-27/livekit-client) |
| PyMuPDF 1.28.2 | [GitHub](https://github.com/pymupdf/PyMuPDF) · AGPL v3 或 Artifex 商业许可 | 11,399 / 2026-12-22 22:34:28Z（`cd8be63`） | PyPI Stats 滚动 `last_month` 179,798,860 次，2026-12-28 读取，接口未返回起止日。[PyPI Stats](https://pypistats.org/api/packages/pymupdf/recent?period=month) |

以 npm 官方发布包复核 LiveKit 2.26.3，SHA-512 与锁文件一致。其发布包含 Apache-2.0 `LICENSE`，内嵌 ts-debounce MIT、Google Protocol Buffers BSD、WebRTC/adapter.js、Buf、tslib 和 loglevel 声明。在 [第三方声明](../../web/public/THIRD_PARTY_NOTICES.txt) 登记前端锁定生产依赖，于 [许可全文](../../web/public/THIRD_PARTY_LICENSES.txt) 保留原文。`@bufbuild/protobuf` 1.10.1 和 `@vue/devtools-api` 6.6.4 的许可文件来自对应上游标签。Vue Devtools 新旧版本同时存在，分别登记。更新依赖时同步这两份文件并检查构建产物。[LiveKit 固定版本 README](https://github.com/livekit/client-sdk-js/blob/v2.26.3/README.md) · [LiveKit 文档](https://docs.livekit.io/) · [LiveKit Issues](https://github.com/livekit/client-sdk-js/issues)

后端安装包元数据和 [1.28.2 上游源码](https://github.com/pymupdf/PyMuPDF/tree/1.28.2) 均证实 PyMuPDF 双许可，AGPL 原文已随声明附上。项目许可为专有条款，当前可核材料未提供 Artifex 商业许可凭据，也未证明当前分发与网络服务配置满足 AGPL。非商用本身不豁免适用义务。PDF 资料解析与 AI 文档读取两处仍依赖该包，许可依据列为发布阻断项。[PyMuPDF 文档](https://pymupdf.readthedocs.io/) · [PyMuPDF Issues](https://github.com/pymupdf/PyMuPDF/issues) · [Artifex 许可说明](https://artifex.com/licensing/)

MiSans 5.0.0 的 Apache-2.0 适用于封装脚本。小米正式协议对字体的署名、改编、再分发和保留原协议另有约定。已注明应用使用 MiSans 并附协议文本。当前依赖实际分发的是第三方子集化的 WOFF2，发布前仍需核对子集制作与当前网页下发方式的许可依据。[包装仓库](https://github.com/dsrkafuu/misans) · [小米协议原件](https://hyperos.mi.com/font-download/MiSans%E5%AD%97%E4%BD%93%E7%9F%A5%E8%AF%86%E4%BA%A7%E6%9D%83%E8%AE%B8%E5%8F%AF%E5%8D%8F%E8%AE%AE.pdf)
