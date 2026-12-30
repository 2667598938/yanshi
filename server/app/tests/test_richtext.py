"""Formatting and summary contracts shared by help articles and notices."""

import pytest

from app.services.richtext import html_to_text, normalize_content, sanitize_html


def test_approved_content_survives_read_after_write():
    source = (
        '<h2>本周计划</h2><p><strong>选读</strong> <a href="/help/plan" title="说明">查看</a></p>'
        '<table><tbody><tr><th colspan="2">科目</th></tr>'
        '<tr><td rowspan="2">数学</td><td><em>极限</em></td></tr></tbody></table>'
        '<img src="/images/example.jpg" alt="示例" width="240" height="120">'
    )
    saved = normalize_content(source, "html")
    assert saved == source
    assert sanitize_html(saved) == saved
    assert html_to_text(saved) == "本周计划 选读 查看 科目 数学 极限"


@pytest.mark.parametrize(
    "url", ["http://example.org/", "https://example.org/", "mailto:team@example.org", "#section"]
)
def test_allowed_link_schemes(url):
    assert sanitize_html(f'<a href="{url}">帮助</a>') == f'<a href="{url}">帮助</a>'


def test_summary_excludes_non_display_content_and_unapproved_attributes():
    source = (
        "<!-- note --><style>p { color: blue }</style>"
        '<p class="draft" style="color:red">A &amp; B <span data-id="3">明日</span></p>'
        '<a href="ftp://example.org/manual" target="_blank">手册</a>'
    )
    saved = sanitize_html(source)
    assert saved == "<p>A &amp; B <span>明日</span></p><a>手册</a>"
    assert html_to_text(saved) == "A & B 明日 手册"


def test_empty_and_plain_text_keep_existing_semantics():
    assert sanitize_html(None) == ""
    assert normalize_content("  1 < 2 & 3 > 2  ", "text") == "1 < 2 & 3 > 2"
