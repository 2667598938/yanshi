# 研时 AI UI 视觉设计与独立复核报告（Google Gemini）

- **负责人与角色**：Google Gemini｜AI 前端视觉设计负责人 & 独立复核成员
- **固定代码基线**：`5035e8b40bc64ec9c3a22fc9a595e9efd17fc935`（`main`）
- **开发分支**：`feat/ai-ui-gemini-20261207`
- **复核环境**：Windows 11 + Node.js `v22.17.0` + 无头 Microsoft Edge（CDP 实机渲染截图，拦截 `/api/v1/*` 注入合成会话与目录数据进行纯前端视觉与响应式回归；未对真实供应商发起调用）

---

## 一、既有视觉体系研究结论

在编写任何新组件前，已完成以下核心文件的研读：

- `web/src/assets/styles/main.css`、`tokens.css`、`typography.css`、`responsive.css`：
  - 主站与管理员后台采用「蓝紫流光」浅色玻璃拟态体系（`--primary: #4f46e5`、`--primary-grad: 135deg #4f46e5 -> #8b5cf6`、`--card: rgba(255,255,255,0.68)`、`backdrop-filter: blur(22px) saturate(170%)`、`--radius: 20px`、`--radius-sm: 12px`），中文优先无衬线字体栈搭配 `tnum` 等宽数字、44px 触控热区和 `:focus-visible` 焦点环。
- `web/src/assets/styles/ai-neural.css` & `web/src/views/AiView.vue`（基线）：
  - AI 空间将规则隔离在 `.ai-wrap.neural` 内，保留独立深色（默认 `#101216`）与浅色（`.theme-light` `#f7f8fb`）/ 跟随系统（`.theme-auto`）主题，并通过 `html.ai-neural-dark` 联动 `DesktopNav` 与 `TabBar`，避免深色 AI 页面嵌在亮白外壳中产生视觉割裂。
- `web/src/components/AdminNav.vue`：
  - 主管理员后台使用顶部横向导航条（`.admin-navigation`），沿用主站 `--card` / `--primary` 玻璃浅色基调。

---

## 二、独占组件交付与实机自检修复

独占新增文件（严格未修改 Codex 3 的 `AiView.vue`、`AiAnswer.vue`、`ai-neural.css`、`TabBar.vue`、`DesktopNav.vue` 及全站 `main.css`、`tokens.css`）：

1. `web/src/components/ai/AiModelPicker.vue`
   - 支持**当前模型**展示、**自动选择**（支持展示实际路由默认模型徽标）、**模型能力**标签（仅渲染声明/验证通过的 `text` / `vision` / `tools` / `reasoning` / `search`）、**不可用原因**提示与禁用态、**清晰选中态**（`Check` 图标 + 选中底色边框 + `aria-selected`）。
   - 空目录仅引导联系管理员，不向普通用户暴露 API Key / Base URL / 服务商配置入口。
2. `web/src/components/ai/AiAttachmentMenu.vue`
   - 统一收敛 **拍照**、**相册**、**文件**、**语音**、**联网搜索** 5 项输入能力；**仅渲染真正可用的能力项**，不展示不可用占位按钮；支持附件数量上限禁用态与联网搜索/语音激活状态反馈；全部不可用时不渲染冗余触发按钮。
3. `web/src/components/ai/AiMessageState.vue`
   - 统一承接 7 项状态与动作：**等待首字**（`waiting`）、**生成中**（`streaming`）、**已完成**（`completed`，含 `tnum` 指标）、**已截断**（`truncated`）、**已停止**（`stopped`）、**失败**（`failed`，`role="alert"`）、**继续回答**（`truncated` 与 `stopped` 均支持触发 `continue`）。
4. `web/src/assets/styles/ai-controls.css`
   - 适配 `.ai-wrap.neural` 深/浅/跟随系统变量，390px 移动端切换为贴边浮层与单列附件网格，遵循 `--ai-visible-height` 避让软键盘，并支持 `prefers-reduced-motion`。
5. `web/tests/ai-controls.test.js`
   - 9 项组件与响应式 CSS 单元测试。

### 视觉升级与实机截图自查修复（已合入独占文件）

结合用户视觉复核反馈与 Antigravity 克制精密光影体系完成组件重塑，并在无头 Edge 1440×900 与 390×844（含模拟软键盘 460px 视口）最新实机截图中验证通过：
1. **Antigravity 双主题玻璃光影重塑**：深色采用烟熏黑曜石半透底色与顶部高光发丝线（`inset 0 1px 0`），浅色采用陶瓷柔雾玻璃并继承研时蓝紫流光主色；移除列表内多余内框线，改用轻量悬停高亮、32px 圆角图标块与右侧圆形渐变对勾。
2. **弹窗互斥与防透底加固**：在 `AiModelPicker.vue` / `AiAttachmentMenu.vue` 增加 `yanshi:ai-popover-open` 互斥关闭事件，并将 `--ac-popover-bg` 提升至 `0.985`（深色 `rgba(18, 20, 27, 0.985)` / 浅色 `rgba(255, 255, 255, 0.985)`）配合 `backdrop-filter: blur(32px) saturate(185%)`，实机截图已彻底消除底层状态栏透字。
3. **附件面板与微开关收敛**：桌面与移动端统一收敛为单列紧凑清单，将 `search`（联网搜索）通过分割线置底并配备微胶囊滑动开关（`.ai-attach-switch`），消除第 5 项折行并降低视觉噪声。
4. **消息状态轻量化与 390px 对齐**：将状态栏收紧为细长内联提示条，390px 下 `.ai-msg-state-actions` 改为自然右侧对齐，消除短文案下的冗余空行。

---

## 三、Codex 3 页面独立复核（PR #133：`feat/ai-assistant-codex3` @ `0edafce8`）

检查矩阵（无头 Edge 实机截图验证）：

| 检查项 | 覆盖情况 | 结论 |
|---|---|---|
| 桌面布局（1440×900） | 已实机截图 | 存在深色模式与外壳割裂问题 |
| 手机布局（390×844） | 已实机截图 | 横向无溢出（`scrollWidth=390`），但底栏与备案文字穿模 |
| 深色主题 | 已实机截图 | **不完整**：外层桌面侧栏与手机底栏仍为亮白 |
| 浅色主题 | 已实机截图 | 可用，但弹窗透底且丢失研时玻璃层次 |
| 390px 宽度 | 已实机截图 | TabBar 6 栏下 `.tab-fab` 仍沿用悬浮圆钮定位并上溢 |
| 键盘弹起（460px） | 已实机截图 | **严重穿模**：`SiteFooter` 备案号穿透到顶部标题栏背后 |
| 模型菜单 | 已实机截图 | 缺不可用具体原因、缺选中对勾、弹窗背景透底 |
| 附件菜单 | 已实机截图 | 不可用能力仍硬编码渲染，联网搜索未收口入菜单 |
| 消息状态 | 已实机截图 | 缺少已停止继续回答、失败与停止未做错误分级、等待与生成中未统一 |

### 具体缺陷清单（已同步通过 PR #133 评论反馈，未越权修改 Codex 3 文件）

1. **[严重 / 390px 键盘弹起 & 移动端] `SiteFooter` 备案文字穿透到 AI 顶部标题栏及底栏背后**
   - **复现**：390×844 触发 `.keyboard-open`（`visualViewport.height = 460`）后，顶部 `研时 AI` 标题与右侧按钮背后直接透出 `豫ICP备2026056816号 / 豫公网安备41162702000343号`；正常态手机端底栏中央专注钮背后也透出备案号。
   - **定位**：`ai-neural.css` `.ai-assistant.keyboard-open` 脱离文档流（`position: fixed; z-index: 105`）且背景使用半透明 `--glass`，同时 `App.vue` 内的 `<SiteFooter />` 在 AI 视图下未被隐藏，在文档流顶部与透明层叠在一起。
   - **建议**：在 `AiView.vue` / `ai-neural.css` 为 `.ai-assistant`（尤其 `.keyboard-open`）使用不透明或带独立不透明底层的面板背景，或协调在 AI 聊天全屏工作区隐藏/隔离 `SiteFooter`。

2. **[严重 / 深色主题] AI 深色主题与 `DesktopNav` / `TabBar` / 页面背景完全割裂**
   - **复现**：桌面端 1440px 与手机端 390px 切换至深色主题后，仅 `.ai-assistant[data-theme="dark"]` 卡片区域变暗，左侧 `DesktopNav`、页面四周 `body` 背景以及手机底部 `TabBar` 依然保持亮白色，形成“黑色方框嵌在亮白外壳中”的强烈割裂感。
   - **定位**：`AiView.vue` 移除了原先基线中的 `syncAppChrome()`（切换 `html.ai-neural-dark`），导致 `main.css` 与 `ai-neural.css` 中已有的 `html.ai-neural-dark .desktop-nav` / `.tabbar` 联动规则全部失效。
   - **建议**：恢复 `darkTheme` 对 `document.documentElement.classList.toggle('ai-neural-dark', ...)` 的同步，并在卸载时清理。

3. **[严重 / 模型菜单 & 附件菜单] 弹窗背景半透明且无毛玻璃遮罩，底层文字严重叠压透字**
   - **复现**：无论桌面端还是 390px 手机端，打开 `#ai-model-menu` 或 `#ai-attachment-menu` 后，底层聊天正文的文字、复选框“使用我的学习记录”与输入框占位符直接穿透显示在菜单选项文字上（如 `Yanshi Pro 2.5`、`拍照`、`文件` 均与底层文字重合）。
   - **定位**：`ai-neural.css` `.ai-assistant .composer-popover` 使用 `background: var(--ai-raised)`（浅色为 `color-mix(in srgb, rgba(255,255,255,0.68), white 74%)` 且无 `backdrop-filter`），透明度过高。
   - **建议**：改用高不透明度毛玻璃底色（>= 0.96）+ `backdrop-filter: blur(24px)`，或直接接入独占组件 `AiModelPicker.vue` 与 `AiAttachmentMenu.vue`。

4. **[中 / 390px 手机底栏] `TabBar.vue` 6 栏模式下中央 `.tab-fab` 仍上浮溢出**
   - **复现**：390px 宽度下 `TabBar` 变为 6 栏（每项 65px），中央专注钮因保留了 `main.css` 的 `.tab-fab { position: absolute; top: -22px; width: 56px; height: 56px; }`，在 6 栏左偏中位置向上突出遮挡输入区下方快捷按钮。
   - **定位**：`TabBar.vue` `<style scoped>` 重写了 `.tab-fab` 胶囊尺寸，但未重置 `position: static; top: auto; width: auto; height: auto; transform: none;`。

5. **[中 / 附件菜单与输入区噪声] 不可用能力仍渲染在菜单中，且输入区上方控件行数偏多**
   - **复现**：`#ai-attachment-menu` 在 `canUseVision=false` 或 `canDictate=false` 时仍硬编码渲染全部 4 个选项（仅置灰），且“联网搜索”未纳入附件菜单，而是与“使用我的学习记录”“学习工具”及长段隐私提示共同占据输入框上方区域，压缩了 390px 对话阅读区（尤其在未展开键盘时）。
   - **建议**：按规范“仅显示真正可用的能力”动态过滤菜单项，并将“联网搜索”统一收口至 `AiAttachmentMenu`。

6. **[中 / 模型菜单] 缺少不可用原因具体说明与选中对勾标识**
   - **复现**：目录返回的 `unavailable_reason`（如 `未获得使用授权`）未在菜单中展示，仅统一显示 `暂不可用`；当前选中项缺少对勾图标，与普通卡片区分度有限。

7. **[中 / 消息状态] 状态机不完整、已停止未提供“继续回答”、失败未做错误视觉分级**
   - **复现**：在已停止（`aborted: true`）与失败（`failed: true`）对话对照测试中，两条消息底部均渲染为完全相同的灰字 `.retry-row` + `重试` 按钮；已停止未提供“继续回答”，失败态也缺乏错误色/警告图标/错误摘要分级。

8. **[轻 / 视觉体系一致性] 弃用 `.neural` 玻璃体系且残留约 250 行死样式**
   - **定位**：`AiView.vue` 将根类名由 `.ai-wrap.neural` 改为 `.ai-wrap.ai-assistant`，导致 `ai-neural.css` 原 1–251 行的 `.neural` 规则成为未命中死代码；同时 `.ai-assistant` 去掉了研时特有的玻璃流光感，转为扁平高对比灰框。

---

## 四、Codex 2 管理员 AI 后台复核（PR #132：`feat/codex-2-ai-admin-20261207` @ `ee573ec7`）

通过独立临时预览挂载 `AdminAIView.vue` 并用无头 Edge 抓取 1440×900（浅色 / 系统深色）与 390×844 截图，复核结论如下：

1. **[严重 / 系统深色模式] `admin-ai.css` 局部深色样式与外层亮色后台导航割裂**
   - **复现**：当系统启用 `prefers-color-scheme: dark` 时，`admin-ai.css` 仅将 `.admin-ai` 容器设为深藏青底 `#191d2c`，但顶部 `AdminNav.vue` 与外围 `body` 背景仍维持 `main.css` 浅蓝紫渐变，呈现“白色顶部栏 + 浅紫底 + 中央深色矩形块”。
   - **建议**：后台主站目前统一为浅色玻璃体系，建议移除 `.admin-ai` 孤立的 `@media (prefers-color-scheme: dark)` 局部覆写，或在全局后台同步深色变量。
2. **[中 / 视觉一致性与手机首屏密度]**
   - 输入框与表头使用实底 `var(--bg)`（`#f2f5ff`），`<dialog class="ai-dialog">` 未使用主站玻璃圆角（`14px` vs `--radius: 20px`）；
   - 390px 手机端进入“模型与发布”时，顶栏双层导航 + 操作钮 + 默认/备用提示卡片 + 说明文案 + 搜索筛选框已占满首屏，模型表格主体需向下滚动才可见，建议适当折叠说明提示或精简首屏间距。

---

## 五、实际测试与验证结果

| 验证项 | 命令 | 退出码 | 实际结果 |
|---|---|---|---|
| 独占组件与 AI 前端测试集 | `node .\node_modules\vitest\vitest.mjs run --pool=forks tests/ai-controls.test.js tests/ai-view.test.js tests/ai-responsive.test.js tests/ai-answer.test.js tests/ai-models-search.test.js tests/ai-settings-owner.test.js tests/ai-settings-p3d.test.js` | `0` | **7 个文件，64 项测试全部通过**（含 `ai-controls.test.js` 9 项） |
| 全站前端生产构建 | `npm run build`（基线 + 独占文件） | `0` | Vite 8.3.5 构建通过（37.43s），输出仓库既有的 `api/index.js` 与 `stores/auth.js` 动静态混用提示 |
| 独占组件无头浏览器实机截图 | Edge Headless CDP（1440×900 & 390×844，深/浅主题，键盘 460px） | `0` | `mobileOverflow: false`，已人工逐张核对 PNG 截图 |
| Codex 3 PR #133 (`0edafce8`) 实机截图 | Edge Headless CDP（1440×900 & 390×844，深/浅主题，键盘 460px，模拟 `/api/v1/*`） | `0` | 已捕获全部场景截图，定位上述 8 项具体视觉/交互缺陷 |
| Codex 2 PR #132 (`ee573ec7`) 实机截图 | Edge Headless CDP（1440×900 浅/深系统主题 & 390×844） | `0` | `adminOverflow390: false`，定位系统深色割裂与移动端首屏密度问题 |
| 真实服务端 / Gateway 端到端联调 | — | — | **BLOCKED / NOT_RUN**：依赖 Codex 1/4 Gateway 路由注册、安全计量闭环与真实授权模型发布 |
| 物理手机真机键盘 & 离线语音 | — | — | **NOT_RUN**：本次使用无头桌面 Edge 模拟 390px 及 `visualViewport` 缩水 |
