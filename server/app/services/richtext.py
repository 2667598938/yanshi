"""帮助与公告共用的富文本白名单。

运营正文只允许排版标签，不允许脚本、样式、事件属性与站外危险协议；
写入与读取都走同一套规则，避免旧草稿或直接改库绕过。
"""

import html
import re

import nh3

ALLOWED_TAGS = {
    "p",
    "br",
    "strong",
    "b",
    "em",
    "i",
    "u",
    "s",
    "del",
    "blockquote",
    "h1",
    "h2",
    "h3",
    "h4",
    "ul",
    "ol",
    "li",
    "a",
    "img",
    "code",
    "pre",
    "hr",
    "table",
    "thead",
    "tbody",
    "tr",
    "th",
    "td",
    "span",
}
ALLOWED_ATTRIBUTES = {
    "a": {"href", "title"},
    "img": {"src", "alt", "width", "height"},
    "th": {"colspan", "rowspan"},
    "td": {"colspan", "rowspan"},
}
ALLOWED_PROTOCOLS = {"http", "https", "mailto"}
TAG_RE = re.compile(r"<[^>]+>")
SPACE_RE = re.compile(r"\s+")


def sanitize_html(value):
    """清洗运营富文本；返回可直接 v-html 的 HTML。"""
    if not value:
        return ""
    return nh3.clean(
        str(value),
        tags=ALLOWED_TAGS,
        attributes=ALLOWED_ATTRIBUTES,
        url_schemes=ALLOWED_PROTOCOLS,
        # Keep the existing link attribute allowlist on both reads and writes.
        link_rel=None,
        strip_comments=True,
    ).strip()


def html_to_text(value):
    """提取纯文本摘要：去标签、反转义、压缩空白。"""
    if not value:
        return ""
    text = TAG_RE.sub(" ", str(value))
    text = html.unescape(text)
    return SPACE_RE.sub(" ", text).strip()


def normalize_content(value, content_format):
    text = (value or "").strip()
    if content_format == "html":
        return sanitize_html(text)
    return text
