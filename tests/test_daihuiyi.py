import unittest
from datetime import timedelta, timezone

from src.sources.daihuiyi import (
    BASE_URL,
    BLOG_URL,
    LOCKED_NOTICE,
    build_feed,
    parse_article_detail,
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

TEXT_ARTICLE_HTML = """<!DOCTYPE html>
<html>
<head><meta name="description" content="图文摘要"></head>
<body>
  <article>
    <section>
      <header><h1>普通图文文章</h1></header>
      <aside><button>复制链接</button></aside>
    </section>
    <div class="_hashed_body_xyz">
      <h2>第一节</h2>
      <p>正文内容，查看 <a href="/blog/other">另一篇文章</a>。</p>
      <p><a href="#section-2">锚点</a> 和 <a href="mailto:test@example.com">邮件</a></p>
      <figure><img src="/media/slide-01.jpg" alt="图 1"></figure>
      <script>alert('drop me')</script>
      <button>分享</button>
    </div>
  </article>
</body>
</html>
"""

VIDEO_ARTICLE_HTML = """<!DOCTYPE html>
<html>
<head><meta name="description" content="视频摘要"></head>
<body>
  <article>
    <section>
      <header>
        <figure class="_hero_hash">
          <video controls poster="/media/video/cover.webp">
            <source src="/media/video/clip.mp4" type="video/mp4">
            <track kind="captions" src="/media/video/captions.vtt">
            <a href="/media/video/clip.mp4">打开视频</a>
          </video>
        </figure>
        <h1>带视频的文章</h1>
      </header>
    </section>
    <div class="_hashed_body_abc">
      <p>视频简介段落。</p>
    </div>
  </article>
</body>
</html>
"""

LOCKED_ARTICLE_HTML = """<!DOCTYPE html>
<html>
<head><meta name="description" content="加密摘要"></head>
<body>
  <main>
    <section>
      <h2>输入密码，继续阅读</h2>
      <form><input id="article-password" type="password"><button type="submit">解锁</button></form>
    </section>
  </main>
</body>
</html>
"""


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

    def test_parse_text_article_cleans_and_absolutizes(self) -> None:
        summary, content = parse_article_detail(TEXT_ARTICLE_HTML, BASE_URL)
        self.assertEqual(summary, "图文摘要")
        self.assertIn('src="https://daihuiyi.com/media/slide-01.jpg"', content)
        self.assertIn('href="https://daihuiyi.com/blog/other"', content)
        self.assertIn('href="#section-2"', content)
        self.assertIn('href="mailto:test@example.com"', content)
        self.assertNotIn("<script", content)
        self.assertNotIn("<button", content)

    def test_parse_video_article_preserves_hero_figure(self) -> None:
        summary, content = parse_article_detail(VIDEO_ARTICLE_HTML, BASE_URL)
        self.assertEqual(summary, "视频摘要")
        self.assertIn("<figure", content)
        self.assertIn('poster="https://daihuiyi.com/media/video/cover.webp"', content)
        self.assertIn('src="https://daihuiyi.com/media/video/clip.mp4"', content)
        self.assertIn('src="https://daihuiyi.com/media/video/captions.vtt"', content)
        self.assertIn('href="https://daihuiyi.com/media/video/clip.mp4"', content)
        self.assertIn("视频简介段落。", content)

    def test_parse_locked_article_omits_password_form(self) -> None:
        summary, content = parse_article_detail(LOCKED_ARTICLE_HTML, BASE_URL)
        self.assertEqual(summary, "加密摘要")
        self.assertIn("加密摘要", content)
        self.assertIn(LOCKED_NOTICE, content)
        self.assertNotIn("<form", content)
        self.assertNotIn("<input", content)

    def test_build_feed_sorts_descending(self) -> None:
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
        locked_item = feed.items[1]
        self.assertIn(LOCKED_NOTICE, locked_item.content_html)


if __name__ == "__main__":
    unittest.main()
