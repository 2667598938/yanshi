# Unbound 设计规范（全站补齐基准）

> 目的：剩余未设计页面按已批准风格补齐，**不要不一样**。本规范从已批准并整合的
> 五个界面提炼，后续每个页面改造批次都以本文 + 共享样式
> `web/src/assets/styles/unbound-design.css` 为准，不再各自发明近似色值。
>
> 批准来源（归档分支 `docs/unbound/approved-designs/*`，整合代码为现行事实）：
>
> | 界面 | 归档 | 整合代码 |
> | --- | --- | --- |
> | 登录 V4 | `design/unbound-login-v4-approved-20261209` | `views/auth/AuthView.vue`、`components/LoginBrandScene.vue`、`assets/styles/auth-redesign.css` |
> | 学习空间 R1 | `design/unbound-space-r1-approved-20261209` | `views/StudySpacesView.vue` |
> | 首页 V3（R3 动效） | `design/unbound-home-v3-approved-20261209` | `views/HomeView.vue`、`assets/styles/home-redesign.css`、`home-campus-redesign.css`、`utils/homeMotion.mjs` |
> | 专注 R3 | 整合分支 `feat/unbound-focus-r3-integration-20261209` | `views/FocusView.vue`、`.focus-workspace` 暖色族 |
> | AI 2D 流体 | `design/unbound-ai-2d-approved-20261209` | `components/unbound/UnboundFluidVisual.vue`、`approvedFluidRenderer.mjs`、`assets/styles/ai-neural.css` |
>
> 另参考全局层：`assets/styles/main.css`（旧蓝紫玻璃拟态，**已被批准风格取代，
> 不作为新页面依据**）、`tokens.css`、`typography.css`、`motion.css`、
> `unbound-release.css`（发布层已把全站拉向白卡 + 淡边框）、`config/brand.js`。

## 1. 设计语言（一句话）

**安静的中性画布 + 纯白卡面 + 一条克制的品牌蓝 + 动效属于对象与交互本身。**
（登录 R3 原注：_"quiet neutral canvas, open architecture, motion belongs to
the object and interaction"_。）

- 不用旧版蓝紫渐变光晕、玻璃拟态模糊作页面底；层次靠 1px 淡边框 + 极淡投影。
- 蓝色只出现在主行动、选中态、链接、焦点与品牌视觉对象上；一屏一个主行动。
- 品牌视觉对象（∞ 丝带、星轨、罗盘、流体）可以有光泽与多色晕染，但**界面
  chrome（按钮/卡片/列表）保持中性**，不跟着对象染色。两个已批准例外：
  专注页整页暖色族、AI 页深色 Neural 底——都只在各自空间内成立，不扩散。

## 2. 色板

规范变量统一 `--ub-*`（定义在 `unbound-design.css`）。各批准页取值有 ±几度的
漂移（如 ink `#172237/#15263d/#17263c`），下表为收敛后的**唯一规范值**；
已批准页面保留其原值，不回改。

### 2.1 浅色（默认）

| 令牌 | 值 | 用途 | 出处 |
| --- | --- | --- | --- |
| `--ub-canvas` | `#f8fafc` | 页面底 | 空间 `#f8fafc`、登录 `#fafbfc`、品牌底 `#f5f7fb` 收敛 |
| `--ub-surface` | `#ffffff` | 卡面、弹层 | 全批准页 |
| `--ub-surface-soft` | `#edf4fd` | 进度轨、弱选中底 | 首页 `--uh-soft` |
| `--ub-field` | `#ffffff` | 输入框底 | 登录 R3 |
| `--ub-field-soft` | `#f1f4f8` | 分段控件轨 | 登录 tabs |
| `--ub-ink` | `#17263c` | 主文字 | 首页 `--uh-ink` |
| `--ub-sub` | `#596b82` | 次级文字 | 首页 `--uh-sub` |
| `--ub-faint` | `#647287` | 弱文字/占位/元信息 | 登录 `--faint` |
| `--ub-border` | `#dce5ef` | 卡片边框 | 首页/空间 |
| `--ub-hairline` | `#e5ebf3` | 分隔线 | 发布层 `--line` |
| `--ub-border-strong` | `#8fb4e8` | 卡片 hover/focus 边框 | 空间页 |
| `--ub-blue` | `#2866ce` | 主行动/选中底 | 首页/空间（品牌配置 `#2866d2` 视为同色） |
| `--ub-blue-deep → --ub-blue-bright` | `#225cca → #367cea` | 大主按钮 115deg 渐变 | 首页「开始专注」 |
| `--ub-blue-soft` | `#eaf2ff` | hover/选中浅底 | 登录 selection |
| `--ub-link` | `#1754b9` | 文字链接、选中文字 | 登录 `--auth-link` |
| `--ub-focus` | `#2c6fe7` | 焦点边框/描边 | 登录 `--auth-focus` |
| `--ub-focus-ring` | `0 0 0 4px rgba(40,102,210,.075)` | 输入框焦点光圈 | 登录 `#2866d213` |

语义色（只表状态，浅底 + 深字成对）：成功 `#177245` / `#e6f4ec`、
警告 `#9a6206` / `#fdf3e0`、危险 `#b53333`（`tokens.css` 既有）/ `#fbecec`、
信息 = link / blue-soft。

专注暖色例外族（仅专注空间）：ink `#4e2531`、muted `#70434a`、
surface `#fff7f2`、line `#e5c8c5`、action `#ae303c`、selected `#ffded2`
（`--ub-focus-*`）。

AI 流体对象的多色晕染（`#75a9f4/#a58be3/#e7a2cb/#edbe7c` 等）只属于
Canvas 绘制，不进 UI 色板；AI 页 chrome 沿用 `ai-neural.css` 的 `--n-*`。

### 2.2 深色

批准页以 `prefers-color-scheme: dark` 切换；规范层同时支持祖先元素
`[data-theme='dark'|'light']` 显式覆盖（显式值胜过系统偏好，为将来全站
主题开关预留；当前全站尚无统一主题开关，不要假设它存在）。

| 令牌 | 深色值 | 出处 |
| --- | --- | --- |
| `--ub-canvas` | `#10141b` | 登录深色画布 |
| `--ub-surface` | `#172338` | 首页深色卡面 |
| `--ub-surface-soft` | `#253951` | 首页 |
| `--ub-field` / `--ub-field-soft` | `#131923` / `#111721` | 登录 |
| `--ub-ink` / `--ub-sub` / `--ub-faint` | `#edf4ff` / `#aebed4` / `#a5b4c8` | 首页/登录 |
| `--ub-border` / `--ub-hairline` | `#33445b` / `#2a3648` | 首页 |
| `--ub-blue`（文字/图标） | `#8bb7ff` | 首页深色蓝 |
| `--ub-blue-deep`（蓝底按钮） | `#3478d9` | 空间深色蓝 |
| `--ub-blue-soft` / `--ub-link` / `--ub-focus` | `#203b5d` / `#a4c9ff` / `#87b9ff` | 登录 |
| 语义色 | 成功 `#7fd6a8`、警告 `#f2c879`、危险 `#ff9d9d`（浅底相应加深） | 规范层补齐 |
| 专注族 | ink `#fff0e7`、surface `#342029`、action `#ffaca2` 等 | 专注页深色 |

深色下阴影改用黑色低透明（见 CSS），不沿用浅色蓝灰投影。

### 2.3 与既有变量的关系

- 外观配置（`stores/appearance.js`）会在运行时注入 `--primary/--bg` 等，
  规范层**不覆盖**它们；新页面用 `--ub-*`，旧页面维持现状，逐步迁移。
- 禁止在新代码里硬编码与上表「差不多」的色值；缺色先扩令牌再用。

## 3. 字体层级

字体栈沿用 `typography.css`：`Inter, 'MiSans VF', 'Noto Sans SC', …`
（`main.js` 已引入 Inter 400–700 与 MiSans 可变字体）。

| 层级 | 令牌 | 值 | 用法 |
| --- | --- | --- | --- |
| 页面主标题 | `--ub-text-display` | `clamp(27px,4vw,40px)` / 650 / 字距 `-0.04em` | 空间页标题；首页问候 `clamp(25px,3vw,34px)`、登录 32px 同族 |
| 区块/弹层标题 | `--ub-text-xl` | 22px / 650 | sheet/modal 标题 |
| 卡片标题 | `--ub-text-md` | 16px / 650 | section-title |
| 正文 | `--ub-text-body` | 15px / 400 / 行高 1.65 | 默认 |
| 次级/按钮小字 | `--ub-text-sm` | 13px | 标签、说明、列表元信息上限 |
| 说明/元信息 | `--ub-text-caption` | 12px | 时间、计数、hint |
| 数字指标 | — | 24–64px / 650 / `tabular-nums` | 倒计时、统计大数字（首页） |

规则：标题字重 650、控件 600、正文 400；标题字距 `-0.02em ~ -0.04em`，
正文不加字距；一切会跳动的数字加 `.ub-num`（等宽数字）；长文本行宽 ≤ 680px；
输入框字号恒 16px（防 iOS 聚焦放大）。

## 4. 间距、圆角、阴影、布局

- **间距** 4pt 网格：`4/8/12/16/20/24/32/40/48/64`（`--ub-space-*`）。
  卡片内边距 20–24px，卡片间距 16–20px，区块间距 32px。
- **页面**：边距 `clamp(16px,2.6vw,36px)`（首页），内容上限 1400px；
  窄内容页 1160px（空间页，`.ub-page--narrow`）。窄屏（≤720px）边距 20/16px。
- **圆角**：小元素 8–10px、**控件 12px**、列表行 16px、**卡片 18–20px**、
  大卡/主视觉 24px、弹层 20–26px、标签/胶囊/进度 999px。
- **阴影**（极淡，靠边框分层）：
  卡片 `0 8px 28px rgba(24,57,84,.027)`；抬升面（登录表单）
  `0 16px 56px rgba(23,34,55,.035)`；卡片 hover
  `0 12px 32px rgba(40,92,164,.078)`；主按钮 `0 4px 12px rgba(40,102,210,.15)`，
  大主按钮 `0 8px 22px rgba(40,102,206,.15)`。
- **断点**：沿用现行体系——`≤720px` 单列、`≤959px` 移动壳、`≥960px` 桌面壳；
  组件内部可用 680/720px 折叠（空间/首页先例），不要新造断点档位。

## 5. 组件规范（共享类清单）

全部为 opt-in 类，在 `unbound-design.css` 中实现，入口 `main.js` 已引入。
**不加类 = 不受影响**，已批准页面零回归；后续页面改造时逐页换用。

### 布局与文字
`.ub-page`（`--narrow`）、`.ub-page-head`、`.ub-eyebrow`（11px 大写字距
`.14em` 的 kicker，空间页先例）、`.ub-title`、`.ub-subtitle`、
`.ub-section`、`.ub-section-head`、`.ub-section-title`、
`.ub-text-sub`、`.ub-text-faint`、`.ub-num`。

### 卡片
`.ub-card`（20px 圆角/20px 内边距）、`--lg`（24px 圆角）、`--flat`、
`--raised`、`--interactive`（hover 上浮 3px + 边框转 `--ub-border-strong`
+ hover 阴影，仅精确指针设备）。

### 按钮
`.ub-btn` 基类（高 ≥46px、圆角 12px、600 字重）+ 变体：
`--primary`（纯蓝）、`--primary-grad`（115deg 渐变，大主行动）、
`--secondary`（白底描边）、`--ghost`、`--danger`、`--danger-ghost`；
尺寸 `--sm`（≥44px）、`--lg`（56px/18px/650，首页开始专注族）、`--block`。
`.ub-icon-btn` 44×44px 图标按钮。
状态：hover 上浮 1px + 提亮（仅指针设备）；active `scale(.98)`；
disabled 透明度 .55 + `not-allowed`；一屏只放一个 primary。

### 表单
`.ub-field` + `.ub-label`（13px/600，聚焦时标签转 link 色，登录先例）+
`.ub-input` / `.ub-select` / `.ub-textarea`（高 48px、圆角 12px、16px 字号；
focus 边框 `--ub-focus` + 4px 光圈；`aria-invalid` 时危险色边框）+
`.ub-field-hint` / `.ub-field-error`。
`.ub-segmented` 分段控件（轨 `--ub-field-soft`、圆角 13px、内钮 9px、
选中白底 + link 色 + 650，登录 tabs 先例；选中态用 `.is-active` 或
`aria-selected/aria-pressed`）。

### 标签与筛选
`.ub-tag`（静态状态标签，`--blue/--success/--warning/--danger`）、
`.ub-pill`（可点筛选胶囊，高 ≥44px，选中蓝底白字）、`.ub-badge`（计数角标）。

### 列表
`.ub-list` + `.ub-list-row`（卡片式行，圆角 16px）或 `.ub-list--divided`
（分隔线式）；行内 `.ub-list-row__main/__title/__meta/__trailing`；
可点行用 `<a>`/`<button>` 同类名，hover 浅蓝底。`.ub-divider` 分隔线。

### 状态
- 空状态 `.ub-empty` + `__title/__sub/__action`：标题说清「没有什么」，
  副文案给下一步，行动按钮只放一个；不放装饰大图冒充内容。
- 加载 `.ub-skeleton` + `__line/__card`（1.45s 流光，与 motion.css 骨架同速）、
  `.ub-loading` + `.ub-spinner`（行内短等待）；整页等待优先骨架屏而非转圈。
- 提示 `.ub-alert`（`--success/--warning/--danger`，220ms 上浮入场，登录消息先例）。
- 进度 `.ub-progress` + `__bar`（轨 soft、条蓝渐变、650ms ease-out，首页目标条先例）。

### 焦点可见性
所有可交互 `.ub-*` 类统一 `:focus-visible { outline: 2px solid var(--ub-focus);
outline-offset: 3px }`（发布层先例）。触控目标最小 44px，无例外。

## 6. 动效规范

| 场景 | 时长 | 曲线 | 先例 |
| --- | --- | --- | --- |
| 按压反馈 | 180ms，`scale(.96–.98)` | `--ub-ease-press` `cubic-bezier(.2,.8,.25,1.2)` | 登录主按钮/空间行动钮 |
| hover 过渡 | 160–240ms | ease / `--ub-ease-out` | 全批准页 |
| 分段滑动/弹层 | 220–300ms | `--ub-ease-control` `cubic-bezier(.2,.8,.25,1)` | 登录 tabs 260ms、dialog 220ms |
| 区块/卡片入场 | 420ms，`translateY(8px)→0` + 淡入 | `--ub-ease-out` `cubic-bezier(.16,1,.3,1)` | 首页 uh-arrive |
| 整页入场 | 580ms，`translateY(18px)→0` | 同上 | 登录 auth-arrive |
| 错峰 | 每级 60ms、上限 6 级 | 同上 | 空间双卡 120ms、登录方式格 18ms/格收敛 |
| 展开/折叠 | 300–440ms | `--ub-ease-out` | 首页 R3 展开 |
| 进度/数字 | 520–650ms | `--ub-ease-out` | 首页目标条、motion.css |
| 环境循环 | 2.4–7s | ease-in-out / linear | 仅品牌视觉对象（丝带/星轨/流体） |

原则：
- 只动 `transform/opacity`（及必要的 `clip-path/height` 展开），不动布局属性做装饰。
- 入场位移 ≤18px、只淡入上浮，不飞入、不旋转整卡；信息不依赖动画传达。
- 环境循环动画**只属于品牌对象**，且必须门控：页面不可见或元素离屏即暂停
  （`composables/useVisualMotion.js`、`LoginBrandScene`、`UnboundFluidVisual`
  先例，Canvas 限 30fps）；普通页面不加无限动画。
- 工具类：`.ub-arrive`（+`--page`），错峰用
  `style="--ub-stagger-index:N"`。

### prefers-reduced-motion（硬规则）
- 本层所有入场/流光/旋转动画与过渡在 `reduce` 下全部关闭，状态即时呈现。
- Canvas/SVG 视觉对象渲染**静态帧**而非停在空白（AI 流体先例），
  并监听偏好变化（`useVisualMotion`）。
- 全局 `motion.css`/`main.css` 已有兜底降级，新页面不得用更高优先级
  把动画加回来。

## 7. 后续页面改造怎么用（每批次照此执行）

1. 页面根加 `.ub-page`（窄内容加 `--narrow`），标题区换
   `.ub-page-head/.ub-title/.ub-subtitle`，区块换 `.ub-section*`。
2. 卡片/按钮/输入/标签/列表/空/加载逐个换共享类；页面 scoped 样式只留
   布局差异，颜色/圆角/阴影/动效一律引用 `var(--ub-*)`，删掉近似硬编码。
3. 旧全局类（`.card/.btn/.pill/.input/.empty` 等蓝紫玻璃拟态）与 `.ub-*`
   不要在同一元素叠用；整页换完再提交，不留半新半旧。
4. 深色只验令牌切换（系统深色 + `[data-theme]`），不写页面级深色色值
   （专注/AI 例外空间除外）。
5. 验收：浅/深两色、390px 与桌面宽度、`prefers-reduced-motion`、
   键盘焦点可见、触控 ≥44px；与批准页并排看不跳戏。
6. 已批准五页（登录/空间/首页/专注/AI）不在改造范围；发现规范与批准页
   冲突时以批准页为准，并回头修订本文与令牌。

## 8. 本层边界

- 本次只建规范层 + 共享基础类，未改造任何具体未设计页面，未改动已批准
  页面视觉（新样式仅新增 `--ub-*` 变量与未被使用的 `.ub-*` 类）。
- 全站主题开关、旧全局样式（`main.css` 玻璃拟态）退役、逐页迁移，
  属于后续批次，不在本层偷偷完成。
