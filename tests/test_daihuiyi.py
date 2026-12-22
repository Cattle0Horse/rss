import unittest
from datetime import timedelta, timezone

from src.sources.daihuiyi import (
    BASE_URL,
    BLOG_URL,
    LOCKED_SUFFIX,
    build_feed,
    parse_article_summary,
    parse_blog_index,
)

INDEX_HTML = """<!DOCTYPE html>
<html lang="zh-CN">
<head>
  <title>Blog — Elise Dai</title>
  <meta name="description" content="Elise Dai 的公开笔记">
</head>
<body>
  <main class="_hash_page">
    <section id="articles" class="_hash_section">
      <a href="/blog/text-post" class="_random_row_1">
        <strong>普通图文文章</strong>
        <span>AI Builders 解读</span>
        <time datetime="2026-08-28">2026-08-28</time>
      </a>
      <a href="/blog/video-post" class="_random_row_2">
        <strong>带视频的文章</strong>
        <span>观察与实践</span>
        <time datetime="2026-09-29">2026-09-29</time>
      </a>
      <a href="/blog/locked-post" class="_random_row_3">
        <strong>加密复盘<svg aria-label="需密码"></svg></strong>
        <span>观察与实践</span>
        <time datetime="2026-09-11">2026-09-11</time>
      </a>
      <a href="/blog/text-post" class="_duplicate_row">
        <strong>重复链接应被去重</strong>
        <span>重复</span>
        <time datetime="2026-08-28">2026-08-28</time>
      </a>
    </section>
  </main>
</body>
</html>
"""

TEXT_ARTICLE_HTML = '<html><head><meta name="description" content="图文摘要"></head></html>'
VIDEO_ARTICLE_HTML = '<html><head><meta name="description" content="视频摘要"></head></html>'
LOCKED_ARTICLE_HTML = '<html><head><meta name="description" content="加密摘要"></head></html>'


class TestDaihuiyiSource(unittest.TestCase):
    def test_parse_blog_index(self) -> None:
        title, description, entries = parse_blog_index(INDEX_HTML, BASE_URL)
        self.assertEqual(title, "Blog — Elise Dai")
        self.assertEqual(description, "Elise Dai 的公开笔记")
        self.assertEqual(len(entries), 3)

        self.assertEqual(entries[0]["link"], "https://daihuiyi.com/blog/text-post")
        self.assertEqual(entries[0]["title"], "普通图文文章")
        self.assertEqual(entries[0]["category"], "AI Builders 解读")
        self.assertEqual(
            entries[0]["pub_date"].tzinfo, timezone(timedelta(hours=8))
        )
        self.assertFalse(entries[0]["locked"])
        self.assertTrue(entries[2]["locked"])

    def test_parse_blog_index_empty_raises(self) -> None:
        with self.assertRaises(ValueError):
            parse_blog_index("<html><body><section id='articles'></section></body></html>")

    def test_parse_article_summary(self) -> None:
        self.assertEqual(parse_article_summary(TEXT_ARTICLE_HTML), "图文摘要")
        self.assertEqual(parse_article_summary("<html><head></head></html>"), "")

    def test_build_feed_sorts_descending_and_marks_locked(self) -> None:
        pages = {
            BLOG_URL: INDEX_HTML,
            "https://daihuiyi.com/blog/text-post": TEXT_ARTICLE_HTML,
            "https://daihuiyi.com/blog/video-post": VIDEO_ARTICLE_HTML,
            "https://daihuiyi.com/blog/locked-post": LOCKED_ARTICLE_HTML,
        }
        feed = build_feed(fetcher=lambda url: pages[url])
        self.assertEqual(feed.id, "daihuiyi")
        self.assertEqual(
            [item.link for item in feed.items],
            [
                "https://daihuiyi.com/blog/video-post",
                "https://daihuiyi.com/blog/locked-post",
                "https://daihuiyi.com/blog/text-post",
            ],
        )
        self.assertEqual(feed.items[0].summary, "视频摘要")
        self.assertEqual(feed.items[1].summary, f"加密摘要{LOCKED_SUFFIX}")

    def test_build_feed_survives_single_detail_failure(self) -> None:
        pages = {
            BLOG_URL: INDEX_HTML,
            "https://daihuiyi.com/blog/text-post": TEXT_ARTICLE_HTML,
            "https://daihuiyi.com/blog/video-post": VIDEO_ARTICLE_HTML,
        }

        def flaky_fetcher(url: str) -> str:
            if url == "https://daihuiyi.com/blog/locked-post":
                raise RuntimeError("boom")
            return pages[url]

        feed = build_feed(fetcher=flaky_fetcher, max_workers=3)
        self.assertEqual(len(feed.items), 3)
        self.assertEqual(
            [item.link for item in feed.items],
            [
                "https://daihuiyi.com/blog/video-post",
                "https://daihuiyi.com/blog/locked-post",
                "https://daihuiyi.com/blog/text-post",
            ],
        )
        self.assertEqual(feed.items[1].summary, f"加密复盘{LOCKED_SUFFIX}")


if __name__ == "__main__":
    unittest.main()
