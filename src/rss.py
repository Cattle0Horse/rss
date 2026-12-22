from email.utils import format_datetime
from html import escape as html_escape
from xml.sax.saxutils import escape as xml_escape
from xml.sax.saxutils import quoteattr

from src.models import Feed


def _wrap_cdata(content: str) -> str:
    return "<![CDATA[" + content.replace("]]>", "]]]]><![CDATA[>") + "]]>"


def render_rss(feed: Feed, self_url: str | None = None) -> str:
    lines = [
        '<?xml version="1.0" encoding="UTF-8"?>',
        '<rss version="2.0" xmlns:content="http://purl.org/rss/1.0/modules/content/" xmlns:atom="http://www.w3.org/2005/Atom">',
        "  <channel>",
        f"    <title>{xml_escape(feed.title)}</title>",
        f"    <link>{xml_escape(feed.link)}</link>",
        f"    <description>{xml_escape(feed.description)}</description>",
        f"    <language>{xml_escape(feed.language)}</language>",
    ]

    if self_url:
        lines.append(
            f'    <atom:link href={quoteattr(self_url)} rel="self" type="application/rss+xml"/>'
        )

    if feed.items:
        latest_pub = max(item.pub_date for item in feed.items)
        lines.append(f"    <lastBuildDate>{format_datetime(latest_pub)}</lastBuildDate>")

    for item in feed.items:
        lines.append("    <item>")
        lines.append(f"      <title>{xml_escape(item.title)}</title>")
        lines.append(f"      <link>{xml_escape(item.link)}</link>")
        lines.append(
            f'      <guid isPermaLink="true">{xml_escape(item.guid)}</guid>'
        )
        lines.append(f"      <pubDate>{format_datetime(item.pub_date)}</pubDate>")
        for category in item.categories:
            lines.append(f"      <category>{xml_escape(category)}</category>")
        lines.append(f"      <description>{xml_escape(item.summary)}</description>")
        if item.content_html:
            lines.append(
                f"      <content:encoded>{_wrap_cdata(item.content_html)}</content:encoded>"
            )
        lines.append("    </item>")

    lines.extend(["  </channel>", "</rss>", ""])
    return "\n".join(lines)


def render_index_html(feeds: list[Feed], base_url: str | None = None) -> str:
    prefix = f"{base_url.rstrip('/')}/" if base_url else ""
    alt_links = "\n".join(
        f'  <link rel="alternate" type="application/rss+xml" title="{html_escape(feed.title, quote=True)}" href="{html_escape(prefix + feed.id + ".xml", quote=True)}">'
        for feed in feeds
    )

    rows = []
    for feed in feeds:
        feed_file = f"{feed.id}.xml"
        feed_url = prefix + feed_file
        latest = (
            max(item.pub_date for item in feed.items).strftime("%Y-%m-%d")
            if feed.items
            else "—"
        )
        rows.append(
            "      <li>\n"
            f'        <div class="title"><a href="{html_escape(feed_url, quote=True)}">{html_escape(feed.title)}</a></div>\n'
            f'        <div class="desc">{html_escape(feed.description)}</div>\n'
            f'        <div class="meta">{len(feed.items)} 篇 · 最新 {latest} · '
            f'<a href="{html_escape(feed.link, quote=True)}">原站</a> · '
            f'<code>{html_escape(feed_url)}</code></div>\n'
            "      </li>"
        )
    list_html = "\n".join(rows)

    return f"""<!DOCTYPE html>
<html lang="zh-CN">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <title>Personal RSS Feeds</title>
{alt_links}
  <style>
    body {{ font-family: system-ui, -apple-system, sans-serif; max-width: 720px; margin: 2.5rem auto; padding: 0 1rem; line-height: 1.6; color: #1f2937; }}
    h1 {{ font-size: 1.5rem; margin-bottom: 0.25rem; }}
    p.lead {{ color: #6b7280; margin-top: 0; }}
    ul {{ list-style: none; padding: 0; display: grid; gap: 1rem; }}
    li {{ border: 1px solid #e5e7eb; border-radius: 8px; padding: 1rem 1.25rem; }}
    .title a {{ font-weight: 600; font-size: 1.05rem; color: #111827; text-decoration: none; }}
    .title a:hover {{ text-decoration: underline; }}
    .desc {{ color: #4b5563; font-size: 0.95rem; margin: 0.25rem 0 0.5rem; }}
    .meta {{ color: #6b7280; font-size: 0.85rem; }}
    .meta a {{ color: #2563eb; }}
    code {{ background: #f3f4f6; padding: 0.1rem 0.35rem; border-radius: 4px; }}
  </style>
</head>
<body>
  <h1>Personal RSS Feeds</h1>
  <p class="lead">由 GitHub Actions 定时抓取生成的独立 RSS 订阅源。</p>
  <ul>
{list_html}
  </ul>
</body>
</html>
"""
