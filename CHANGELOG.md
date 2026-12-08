# 变更记录

格式参考 Keep a Changelog；版本号遵循语义化版本。生产发布的 SHA 以服务器 `/etc/yanshi/release.env` 的 `RELEASE_SHA` 为准。

## [Unreleased]

### Added
- 工程基线：ruff format/check、prettier、CI 门禁（待 workflow 权限后进入 main）
- 协作文件：CONTRIBUTING、SECURITY、CODEOWNERS、PR/issue 模板、dependabot
- 架构现状图与数据字典：`docs/architecture/`、`docs/data/`

### Changed
- 后端 163 个文件、前端 153 个文件统一格式，行为不变
- 积压 PR 按集群收口：房间生命周期、注册隐私、梦校引用、排行榜边界、onboarding、身份、备份、游客数据、AI 额度

## [0.1.0] - 2026-12-07

### Added
- 首个可访问的生产版本 `https://duzhi.xin`：学习计时、错题、统计、房间、AI 管理后台
