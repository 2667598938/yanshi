# 帮助反馈搜索与分页浏览器验收（2026-12-09）

真实本地 Chromium 流程：

1. 管理员创建一个测试会员、一个帮助分类、21 篇已发布文章。
2. 同一用户对 21 篇文章各提交一条“未解决”反馈，评语均含 `batch_<后缀>`。
3. 管理员打开 `/admin/help` 的“反馈”页，搜索该批次号。
4. 首页显示 20 张反馈卡、`共 21 条`、`1–20 / 21`。
5. 点击“下一页”，显示 1 张反馈卡、`21–21 / 21`。
6. 再搜索第 07 条完整评语，只剩 1 条。

## 结果

`run.json` 记录 `page1_cards=20`、`page2_cards=1`、总数和单条搜索均一致，`passed=true`。该证据证明后台模糊搜索与每页 20 条分页，不证明批量处置、导出或全文检索。

## 复现

```bash
cd docs/specification-baseline/evidence/20261209-help-feedback-search-browser
YANSHI_ADMIN_PASSWORD=Admin2028 python smoke.py
```
