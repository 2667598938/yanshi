# 网站装修运行说明

后台入口 `/admin/appearance`，公开读取接口 `GET /api/v1/site/appearance`。网站装修是一套受控配置，不允许管理员写入 HTML、CSS 或脚本。

## 1. 版本状态

- `draft`：草稿，可反复编辑，不影响线上。
- `published`：当前线上版本，公开接口读取的就是它。
- `archived`：历史版本，发布新版本时自动归档。

版本号从 1 递增，每版保存完整配置。发布前可实时预览；回滚会复制所选历史版本并生成一个新的线上版本，不会覆盖历史记录。

草稿创建、修改、发布及回滚与对应的审计记录在同一事务提交。后台审计可按 `admin.appearance.` 查询，记录包含操作者、目标版本 ID 和版本号，回滚还记录源版本 ID。

## 2. 后台接口

- `GET /api/v1/admin/appearance`
- `POST /api/v1/admin/appearance/preview`：只校验并返回归一化配置，不落库。
- `POST /api/v1/admin/appearance`：新建草稿。
- `PATCH /api/v1/admin/appearance/{id}`：仅草稿可改；已发布返回 409。
- `POST /api/v1/admin/appearance/{id}/publish`：发布草稿，旧版本自动归档。
- `POST /api/v1/admin/appearance/{id}/rollback`：复制该版本并立即发布为新版本；草稿不能作为回滚源。

## 3. 可配置字段

| 字段 | 约束 |
|---|---|
| `brand_name` | 1-30 字，不能为空 |
| `tagline` / `nav_subtitle` / `hero_title` / `hero_subtitle` | 分别 60 / 40 / 80 / 200 字 |
| `hero_image_url` | `https://` 或站内 `/` 路径，留空使用几何装饰 |
| `hero_cta_label` / `hero_cta_path` | 20 / 120 字；路径必须以 `/` 开头且不能是 `//` |
| `primary_color` / `accent_color` / `background_color` / `wash_color` | 必须是 `#RRGGBB` |
| `show_home_hero` | 布尔值；关闭时首页不显示主视觉 |
| `footer_text` | 200 字以内 |

未知字段返回 400，不执行任意表达式、SQL 或脚本。颜色会写入 CSS 变量，导航、页脚、登录页和首页主视觉同步更新。

## 4. 前端生效范围

- 浏览器标题、桌面导航、后台导航、登录页品牌、页脚和首页 `SiteHero`。
- `document.documentElement` 的主题变量：`--primary`、`--primary-grad`、`--bg`、`--brand-*`。
- 公开接口读取失败时继续使用最近一次本地缓存；缓存不可用时使用内置品牌，不会白屏。

## 5. 边界

- 装修配置不改变业务数据、权限和订单价格。
- 主图只作为 `<img>` 展示，不由后端代理抓取。
- 旧后台配置项 `site_name` 仍保留在历史接口中；视觉品牌以已发布装修版本为准。
- 回滚版本与历史版本都保留在 `site_theme_versions`，不做物理删除。
