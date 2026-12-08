# 网站装修浏览器验收（2026-12-09）

本目录保存本地真实 Chromium 验收：管理员在 `/admin/appearance` 新建草稿、填写品牌/主视觉/配色、保存并发布；用户新账号打开首页，确认主视觉、导航品牌、页脚文案和主题色生效；随后发布临时版本并在后台回滚到原版本，确认生成新版本且公开配置恢复。

- 页面：后台 `/admin/appearance`；用户首页 `/`。
- 视口：1366×900。
- 通过项：`preview_works=true`、`draft_saved=true`、`published_version` 存在、`home_hero_visible=true`、`nav_brand_visible=true`、`footer_brand_visible=true`、`theme_color_applied=#0f766e`、`rollback_works=true`。
- 控制台：`console_errors=[]`、`failed_responses=[]`；登录前 `/auth/refresh` 401 作为既有探测记录，不计业务失败。
- 截图：`01-admin-appearance.png`（后台编辑与版本记录）、`02-user-home-theme.png`（用户首页生效）。
- `run.json` SHA-256：`db9d917430cc7c9d06e53442ce135691ff7e16103265f2b761e70f387d344b76`；`smoke.py` SHA-256：`8c59293e01ef2f5a9f8b5eea6b49b8cc72bb7a80c7bbce0f061307acf6c30799`。

运行命令：

```bash
YANSHI_ADMIN_PASSWORD=*** python3 smoke.py
```

`run.json` 为真实运行输出；版本号、时间与测试账号由本次运行生成，不作为固定种子。CI 与空库迁移验证另见提交记录。
