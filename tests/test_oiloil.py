from datetime import timedelta, timezone
import json
import unittest

from src.sources.oiloil import (
    BASE_URL,
    HOME_URL,
    PREVIEW_NOTICE,
    PREVIEW_SUFFIX,
    build_feed,
    parse_catalog,
    parse_section_dates,
)


def _next_f_script(payload: str) -> str:
    return f"<script>self.__next_f.push({json.dumps([1, payload], ensure_ascii=False)})</script>"


def _home_html() -> str:
    hoisted_excerpt = "被 React Flight 提升到独立 T 块的中文实战摘要。"
    catalog = [
        {
            "id": "blog:post-1",
            "kind": "blog",
            "slug": "post-1",
            "title": "博客文章 1",
            "excerpt": "博客原始摘要",
            "url": "/blog/post-1",
            "access": "free",
        },
        {
            "id": "course:guide-a",
            "kind": "course",
            "slug": "guide-a",
            "title": "实战指南 A",
            "excerpt": "$9a",
            "url": "/articles/guide-a",
            "access": "paid",
        },
        {
            "id": "curated:curated-b",
            "kind": "curated",
            "slug": "curated-b",
            "title": "精选译文 B",
            "excerpt": "",
            "url": "/articles/curated-b",
            "access": "free",
        },
        {
            "id": "course:paid-no-excerpt",
            "kind": "course",
            "slug": "paid-no-excerpt",
            "title": "无摘要付费指南",
            "excerpt": "",
            "url": "/articles/paid-no-excerpt",
            "access": "paid",
        },
        {
            "id": "course:undated",
            "kind": "course",
            "slug": "undated",
            "title": "缺日期文章应跳过",
            "excerpt": "不会被收录",
            "url": "/articles/undated",
            "access": "free",
        },
    ]
    hoisted_bytes = hoisted_excerpt.encode("utf-8")
    flight = (
        f"9a:T{len(hoisted_bytes):x},{hoisted_excerpt}"
        f'10:{{"searchCatalogItems":{json.dumps(catalog, ensure_ascii=False)}}}\n'
    )
    return (
        '<!DOCTYPE html><html lang="zh-CN"><head>'
        "<title>Oil Book · 宣传副标题</title>"
        '<meta name="description" content="Oil 欧呦的 AI 实战课程与模型实测站">'
        '<script type="application/ld+json">'
        '[{"@context": "https://schema.org", "@type": "WebSite", "name": "Oil Book"}]'
        "</script>"
        f"</head><body>{_next_f_script(flight)}</body></html>"
    )


BLOG_INDEX_HTML = """<!DOCTYPE html>
<html>
<head>
<script type="application/ld+json">
[{
  "@context": "https://schema.org",
  "@type": "Blog",
  "blogPost": [
    {
      "@type": "BlogPosting",
      "headline": "博客文章 1",
      "datePublished": "2026-12-16",
      "url": "https://book.oiloil.org/blog/post-1"
    },
    {
      "@type": "BlogPosting",
      "headline": "跨板块文章",
      "datePublished": "2026-12-19",
      "url": "https://book.oiloil.org/articles/guide-a"
    }
  ]
}]
</script>
</head>
<body></body>
</html>
"""

ARTICLES_INDEX_HTML = (
    "<!DOCTYPE html><html><body>"
    + _next_f_script(
        '1:{"items":['
        '{"slug":"guide-a","title":"实战指南 A","date":"2026-12-19"},'
        '{"slug":"paid-no-excerpt","title":"无摘要付费指南","date":"2026-12-18"}'
        "]}\n"
    )
    + "</body></html>"
)

CURATED_INDEX_HTML = (
    "<!DOCTYPE html><html><body>"
    + _next_f_script(
        '1:{"items":[{"slug":"curated-b","title":"精选译文 B","date":"2026-12-20"}]}\n'
    )
    + "</body></html>"
)


class TestOiloilSource(unittest.TestCase):
    def test_parse_catalog_decodes_flight_chunks_and_access_notices(self) -> None:
        title, desc, entries = parse_catalog(_home_html(), BASE_URL)
        self.assertEqual(title, "Oil Book")
        self.assertEqual(desc, "Oil 欧呦的 AI 实战课程与模型实测站")
        self.assertEqual(len(entries), 5)

        self.assertEqual(entries[0]["summary"], "博客原始摘要")
        self.assertEqual(
            entries[1]["summary"],
            f"被 React Flight 提升到独立 T 块的中文实战摘要。{PREVIEW_SUFFIX}",
        )
        self.assertEqual(entries[2]["summary"], "")
        self.assertEqual(entries[3]["summary"], PREVIEW_NOTICE)

    def test_parse_catalog_and_section_dates_missing_raise(self) -> None:
        with self.assertRaises(ValueError):
            parse_catalog("<html><body></body></html>")
        with self.assertRaises(ValueError):
            parse_section_dates("<html><body></body></html>", "博客")

    def test_build_feed_uses_index_pages_only_and_merges_categories(self) -> None:
        pages = {
            HOME_URL: _home_html(),
            f"{BASE_URL}/blog": BLOG_INDEX_HTML,
            f"{BASE_URL}/articles": ARTICLES_INDEX_HTML,
            f"{BASE_URL}/curated": CURATED_INDEX_HTML,
        }
        requested: list[str] = []

        def fake_fetcher(url: str) -> str:
            requested.append(url)
            return pages[url]

        feed = build_feed(fetcher=fake_fetcher)
        self.assertEqual(set(requested), set(pages.keys()))
        self.assertEqual(feed.id, "oiloil")
        self.assertEqual(feed.title, "Oil Book")
        self.assertEqual(
            [item.link for item in feed.items],
            [
                "https://book.oiloil.org/articles/curated-b",
                "https://book.oiloil.org/articles/guide-a",
                "https://book.oiloil.org/articles/paid-no-excerpt",
                "https://book.oiloil.org/blog/post-1",
            ],
        )
        self.assertEqual(feed.items[0].summary, "")
        self.assertEqual(feed.items[0].pub_date.tzinfo, timezone(timedelta(hours=8)))
        self.assertEqual(feed.items[1].categories, ("博客", "实战指南"))
        self.assertEqual(feed.items[2].summary, PREVIEW_NOTICE)
        self.assertEqual(feed.items[3].summary, "博客原始摘要")


if __name__ == "__main__":
    unittest.main()
