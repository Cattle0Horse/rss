import unittest
from datetime import timedelta, timezone

from src.sources.daihuiyi import (
    BASE_URL,
    BLOG_URL,
    LOCKED_NOTICE,
    build_feed,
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


class TestDaihuiyiSource(unittest.TestCase):
    def test_parse_blog_index_dedups_sorts_and_marks_locked(self) -> None:
        title, description, items = parse_blog_index(INDEX_HTML, BASE_URL)
        self.assertEqual(title, "Blog — Elise Dai")
        self.assertEqual(description, "Elise Dai 的公开笔记")
        self.assertEqual(
            [item.link for item in items],
            [
                "https://daihuiyi.com/blog/video-post",
                "https://daihuiyi.com/blog/locked-post",
                "https://daihuiyi.com/blog/text-post",
            ],
        )
        self.assertEqual(items[0].title, "带视频的文章")
        self.assertEqual(items[0].summary, "")
        self.assertEqual(items[0].categories, ("观察与实践",))
        self.assertEqual(items[0].pub_date.tzinfo, timezone(timedelta(hours=8)))
        self.assertEqual(items[1].summary, LOCKED_NOTICE)
        self.assertEqual(items[2].summary, "")

    def test_parse_blog_index_empty_raises(self) -> None:
        with self.assertRaises(ValueError):
            parse_blog_index("<html><body><section id='articles'></section></body></html>")

    def test_build_feed_fetches_index_only(self) -> None:
        requested: list[str] = []

        def fake_fetcher(url: str) -> str:
            requested.append(url)
            return INDEX_HTML

        feed = build_feed(fetcher=fake_fetcher)
        self.assertEqual(requested, [BLOG_URL])
        self.assertEqual(feed.id, "daihuiyi")
        self.assertEqual(len(feed.items), 3)


if __name__ == "__main__":
    unittest.main()
