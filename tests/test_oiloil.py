import unittest
from datetime import timedelta, timezone

from src.sources.oiloil import (
    BASE_URL,
    HOME_URL,
    PREVIEW_SUFFIX,
    SITEMAP_URL,
    build_feed,
    parse_article_detail,
    parse_section_index,
    parse_sitemap_dates,
)

HOME_HTML = """<!DOCTYPE html>
<html lang="zh-CN">
<head>
  <title>Oil Book · 宣传副标题</title>
  <meta name="description" content="Oil 欧呦的 AI 实战课程与模型实测站">
  <script type="application/ld+json">
  [{"@context": "https://schema.org", "@type": "WebSite", "name": "Oil Book"}]
  </script>
</head>
<body></body>
</html>
"""

SITEMAP_XML = """<?xml version="1.0" encoding="UTF-8"?>
<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">
  <url>
    <loc>https://book.oiloil.org/articles/guide-a</loc>
    <lastmod>2026-12-19</lastmod>
  </url>
  <url>
    <loc>https://book.oiloil.org/articles/curated-b/</loc>
    <lastmod>2026-12-20</lastmod>
  </url>
</urlset>
"""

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
      "headline": "重复跨板块文章",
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

ARTICLES_INDEX_HTML = """<!DOCTYPE html>
<html>
<head>
<script type="application/ld+json">
[{
  "@context": "https://schema.org",
  "@type": "CollectionPage",
  "mainEntity": {
    "@type": "ItemList",
    "itemListElement": [
      {
        "@type": "ListItem",
        "position": 1,
        "name": "实战指南 A",
        "url": "https://book.oiloil.org/articles/guide-a"
      }
    ]
  }
}]
</script>
</head>
<body></body>
</html>
"""

CURATED_INDEX_HTML = """<!DOCTYPE html>
<html>
<head>
<script type="application/ld+json">
[{
  "@context": "https://schema.org",
  "@type": "CollectionPage",
  "mainEntity": {
    "@type": "ItemList",
    "itemListElement": [
      {
        "@type": "ListItem",
        "position": 1,
        "name": "精选译文 B",
        "url": "https://book.oiloil.org/articles/curated-b"
      }
    ]
  }
}]
</script>
</head>
<body></body>
</html>
"""

FREE_ARTICLE_HTML = """<!DOCTYPE html>
<html>
<head>
  <meta name="description" content="备用摘要">
  <script type="application/ld+json">
  [{
    "@type": "BlogPosting",
    "headline": "博客文章 1",
    "description": "JSON-LD 摘要",
    "datePublished": "2026-12-16",
    "isAccessibleForFree": true
  }]
  </script>
</head>
<body></body>
</html>
"""

PREVIEW_ARTICLE_HTML = """<!DOCTYPE html>
<html>
<head>
  <script type="application/ld+json">
  [{
    "@type": "Article",
    "headline": "实战指南 A",
    "description": "试读摘要",
    "datePublished": "2026-12-19",
    "isAccessibleForFree": false
  }]
  </script>
</head>
<body></body>
</html>
"""

CURATED_ARTICLE_HTML = """<!DOCTYPE html>
<html>
<head>
  <script type="application/ld+json">
  [{
    "@type": "Article",
    "headline": "精选译文 B",
    "description": "译文摘要",
    "datePublished": "2026-12-20",
    "isAccessibleForFree": true
  }]
  </script>
</head>
<body></body>
</html>
"""


class TestOiloilSource(unittest.TestCase):
    def test_parse_sitemap_dates(self) -> None:
        dates = parse_sitemap_dates(SITEMAP_XML)
        self.assertEqual(
            dates,
            {
                "https://book.oiloil.org/articles/guide-a": "2026-12-19",
                "https://book.oiloil.org/articles/curated-b": "2026-12-20",
            },
        )

    def test_parse_section_index_blog_and_collection(self) -> None:
        blog_entries = parse_section_index(BLOG_INDEX_HTML, "博客", BASE_URL)
        self.assertEqual(len(blog_entries), 2)
        self.assertEqual(blog_entries[0]["date_str"], "2026-12-16")
        self.assertEqual(blog_entries[0]["category"], "博客")

        article_entries = parse_section_index(ARTICLES_INDEX_HTML, "实战指南", BASE_URL)
        self.assertEqual(len(article_entries), 1)
        self.assertEqual(article_entries[0]["title"], "实战指南 A")
        self.assertEqual(article_entries[0]["date_str"], "")

    def test_parse_section_index_empty_raises(self) -> None:
        with self.assertRaises(ValueError):
            parse_section_index("<html><body></body></html>", "博客")

    def test_parse_free_article_detail(self) -> None:
        detail = parse_article_detail(FREE_ARTICLE_HTML)
        self.assertEqual(detail["title"], "博客文章 1")
        self.assertEqual(detail["summary"], "JSON-LD 摘要")
        self.assertEqual(detail["date_str"], "2026-12-16")
        self.assertTrue(detail["is_free"])
        self.assertNotIn(PREVIEW_SUFFIX, detail["summary"])

    def test_parse_preview_article_appends_notice(self) -> None:
        detail = parse_article_detail(PREVIEW_ARTICLE_HTML)
        self.assertFalse(detail["is_free"])
        self.assertEqual(detail["summary"], f"试读摘要{PREVIEW_SUFFIX}")

    def test_build_feed_includes_all_merges_categories_and_survives_failure(self) -> None:
        pages = {
            HOME_URL: HOME_HTML,
            SITEMAP_URL: SITEMAP_XML,
            f"{BASE_URL}/blog": BLOG_INDEX_HTML,
            f"{BASE_URL}/articles": ARTICLES_INDEX_HTML,
            f"{BASE_URL}/curated": CURATED_INDEX_HTML,
            f"{BASE_URL}/blog/post-1": FREE_ARTICLE_HTML,
            f"{BASE_URL}/articles/guide-a": PREVIEW_ARTICLE_HTML,
            f"{BASE_URL}/articles/curated-b": CURATED_ARTICLE_HTML,
        }

        feed = build_feed(fetcher=lambda url: pages[url], max_workers=3)
        self.assertEqual(feed.id, "oiloil")
        self.assertEqual(feed.title, "Oil Book")
        self.assertEqual(
            [item.link for item in feed.items],
            [
                "https://book.oiloil.org/articles/curated-b",
                "https://book.oiloil.org/articles/guide-a",
                "https://book.oiloil.org/blog/post-1",
            ],
        )
        self.assertEqual(feed.items[1].categories, ("博客", "实战指南"))
        self.assertEqual(feed.items[0].pub_date.tzinfo, timezone(timedelta(hours=8)))

        capped = build_feed(fetcher=lambda url: pages[url], max_workers=2, max_items=2)
        self.assertEqual(len(capped.items), 2)

        def flaky(url: str) -> str:
            if url.endswith("/post-1"):
                raise RuntimeError("timeout")
            return pages[url]

        resilient = build_feed(fetcher=flaky, max_workers=3)
        self.assertEqual(len(resilient.items), 3)
        self.assertEqual(resilient.items[2].summary, "博客文章 1")


if __name__ == "__main__":
    unittest.main()
