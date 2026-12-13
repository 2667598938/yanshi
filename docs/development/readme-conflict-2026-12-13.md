# 接入审阅分支时如何处理根 README

[开发导航](README.md) · [刷新分支](verify-inventory.md#当前分支和开放-pr) · [#236 文档接续](recovery-2026-12-12.md#文档如何接续) · [试合工具](../../tools/check_integration.py)

**建议以 #235 的根目录导航为底稿，逐项保留审阅分支的模型授权、配置和账号恢复说明。** 2026-12-13 将 [#235 第十三批](https://github.com/2667598938/yanshi/commit/033958582ca25d5d03bcb6dcfd8afe8c7f07b719) 与十段审阅提交分别试合，均只在根目录 `README.md` 冲突。十段使用同一个 README 对象 `bb0ff5f207fddc673af973cf752c7eb7a4aa07c0`。整份采用它会重新引入 22 处失效引用。以下对照未解决冲突，也未合并任何分支。

## 复现两版结果

在包含本工具的整理分支运行。按[取回方法](review-2026-12-13.md#查找逐文件差异)准备对应提交，保留共同历史。左边固定为 #235，右边以第十段为例。

```bash
org=033958582ca25d5d03bcb6dcfd8afe8c7f07b719
review=0fb4da41a97b8a457e907e0101f81b5b0265f262
git diff "$(git merge-base "$org" "$review")" "$review" -- README.md
python tools/check_integration.py --compare-docs "$org" "$review"
```

最后一条预期退出 **1**。保留 Git 冲突，`left` 和 `right` 分别用命令中第一个、第二个提交的整份冲突文件替换内存里的冲突文本，其余文件使用同一棵试合树。工具会同时检查别处指向该文件的链接。即使两版都没有坏链，冲突也需人工处理。交换参数后按提交号识别结果。

| 右侧固定版本 | 每次试合的 Markdown 数 | 用 #235 根说明 | 用审阅分支根说明 | 试合树迁移头 |
| --- | ---: | --- | --- | --- |
| [第一至四段](review-2026-12-13.md#从哪一段开始) | 389 | 1,226 链接，0 错误 | 1,234 链接，22 错误 | `f8c47a13e021` |
| [第五段](review-2026-12-13.md#从哪一段开始) | 390 | 同上 | 同上 | `f8c47a13e021` |
| [第六至八段](review-followup-2026-12-13.md#从第五段继续)及[第九至十段](review-guest-mobile-2026-12-13.md#接入顺序) | 390 | 同上 | 同上 | `9ce3a22bf947` |

用 `HEAD` 替换 `"$org"` 可核对新提交，新增文档会改变总数。只有一个冲突且两侧同一路径均为普通 Markdown 文件时才做双版本对照。删除与修改冲突、多处冲突等情况见 `skipped` 提示。无 Markdown 冲突时执行常规检查。`--compare-docs` 与 `--migrations-only` 不能同时使用。这里的两两试合未纳入 #230、#231 等其他迁移，仍需[检查多条迁移线](recovery-2026-12-12.md#一次检查多条迁移线)。

## 保留哪些内容

1. 保留[整理后的入口](../../README.md)和[单执行者约定](../../AGENTS.md)。旧链接中，登录、品牌、开场、同步和早期验收共 5 个文件已移到[历史资料](../history/README.md)，16 份运营手册及 1 份发布快照已移到[运营目录](../operations/README.md)。文件名未变。无需把文件复制回 `docs/` 根目录。
2. 对照候选的[模型使用说明](https://github.com/2667598938/yanshi/blob/0fb4da41a97b8a457e907e0101f81b5b0265f262/README.md#L29)和[配置表](https://github.com/2667598938/yanshi/blob/0fb4da41a97b8a457e907e0101f81b5b0265f262/README.md#L120-L121)。保留平台维护模型目录、用户无需提交个人密钥、历史密钥不得用于调用的候选要求。在[本机配置](local.md#查配置)区分模型可见、请求授权、计价与结算，保留生产加密密钥独立配置要求。
3. 对照[找回说明](https://github.com/2667598938/yanshi/blob/0fb4da41a97b8a457e907e0101f81b5b0265f262/README.md#L192)。普通成员在开放找回时使用已验证邮箱。管理员与独立 Owner 恢复走获批流程，生产通道仍待验收。勿恢复旧版直接改库或代设密码建议。
4. 保留[离线演示命令](https://github.com/2667598938/yanshi/blob/0fb4da41a97b8a457e907e0101f81b5b0265f262/README.md#L148-L157)。在最终候选单独生成和比对演示文件，避免用别的提交生成的 HTML 覆盖本版。

## 检查自动合并后的文档

十次试合中，[人工交易](../operations/manual-commerce-operation.md)、[公告](../operations/notice-operation.md)和[发布快照](../operations/release-readiness-2026-12-09.md)均跟随改名进入 `docs/operations/`，试合树中的文件对象与对应审阅提交的旧路径一致。链接指向当前整理分支，候选中的新段落仍需随业务审查。

链接检查不会自动为 `docs/` 根目录新增页面补入口。接入时另查以下差异。

- 按 [#236 的归类建议](recovery-2026-12-12.md#文档如何接续)收录 NewAPI 试运行和学习场景回归。第十段两页与 #236 相同，各保留一份。
- 第五段起增加[邮箱注册确认说明](https://github.com/2667598938/yanshi/blob/0fb4da41a97b8a457e907e0101f81b5b0265f262/docs/email-registration-confirmation.md)，接入时在开发目录补入口。对照[注册与会话复测](review-2026-12-13.md)，不能用合成回执证明真实邮件送达。
- 对照[第十段验收索引](https://github.com/2667598938/yanshi/blob/0fb4da41a97b8a457e907e0101f81b5b0265f262/docs/specification-baseline/management/ENGINEERING-ACCEPTANCE-CANDIDATE.md#L27)与 #236 的来源标注差异，保留两版历史。两者均为候选，不能据此签收。人工整合后在目标检出中暂存新增、改名文件，运行 `python tools/check_docs.py` 再核对目录入口。

## 离线演示对照

两个独立临时副本分别取上面的 `org` 和 `review`。使用 Node 24.24.0、npm 11.21.3、Vitest 4.1.12 和锁文件一致的已有依赖副本。本次未验证全新离线安装。进入各自的 `web/`，运行 `node scripts/build-neural-demo.mjs`，将生成的 `public/previews/ai-neural.html` 与本版原文件逐字节比较，再运行 `npm exec --offline -- vitest run tests/ai-demo.test.js`。

| 提交 | 本版生成结果 | HTML 的 SHA-256 | 测试 |
| --- | --- | --- | --- |
| `0339585` | 一致 | `b7d13ef1250823b597fe9e3e858ebf0c10d6cbf925c7d8e8eb2a0a995f93a8f3` | 3/3 |
| `0fb4da4` | 一致 | `48a58bb42d99dac751bd01e37fb8288fe1df0427fc07e6fe321a1367a8629b03` | 3/3 |

两份 HTML 跨版本不同。用 `git diff "$org" "$review" -- web/public/previews/ai-neural.html` 复查差异。离线测试覆盖模拟输出、主题与重置、停止后计时器行为，未调用真实模型。
