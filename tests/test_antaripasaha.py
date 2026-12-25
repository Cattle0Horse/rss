import unittest
from datetime import datetime, timezone

from src.sources.antaripasaha import (
    BASE_URL,
    BLOG_URL,
    build_feed,
    parse_article_summary,
    parse_blog_index,
    parse_date,
)

INDEX_HTML = """<!DOCTYPE html>
<html lang="en">
<head>
  <title>Antaripa Saha</title>
  <meta name="description" content="Antaripa Saha is an applied AI consultant working on evals, search, retrieval, and LLM systems.">
</head>
<body>
  <main id="main-content">
    <ul class="article-list-minimal">
      <li>
        <a class="article-list-item" target="_blank" rel="noreferrer" href="https://www.decodingai.com/p/failure-patterns-in-ai-traces">
          <div class="article-list-meta">
            <span class="article-list-date">Dec 22, 2026</span>
            <span class="article-list-dot">•</span>
            <span class="article-list-category">Evals</span>
          </div>
          <span class="article-list-title">How to Find Failure Patterns in Your AI Traces</span>
        </a>
      </li>
      <li>
        <a class="article-list-item" href="/blogs/when-search-needs-to-see">
          <div class="article-list-meta">
            <span class="article-list-date">Jul 11, 2026</span>
            <span class="article-list-dot">•</span>
            <span class="article-list-category">RAG</span>
          </div>
          <span class="article-list-title">When Search Needs to See</span>
        </a>
      </li>
      <li>
        <a class="article-list-item" target="_blank" rel="noreferrer" href="https://parlance-labs.com/blog/posts/auto-evals/">
          <div class="article-list-meta">
            <span class="article-list-date">Jul 11, 2026</span>
            <span class="article-list-dot">•</span>
            <span class="article-list-category">Evals</span>
          </div>
          <span class="article-list-title">Do Automated Evals Work?</span>
        </a>
      </li>
      <li>
        <a class="article-list-item" href="/blogs/why-doing-hard-things-matter">
          <div class="article-list-meta">
            <span class="article-list-date">Sept 16, 2024</span>
            <span class="article-list-dot">•</span>
            <span class="article-list-category">Thoughts</span>
          </div>
          <span class="article-list-title">why doing hard things matter?</span>
        </a>
      </li>
      <li>
        <a class="article-list-item" href="/blogs/why-do-humans-forget">
          <div class="article-list-meta">
            <span class="article-list-date">April 29, 2025</span>
            <span class="article-list-dot">•</span>
            <span class="article-list-category">Memory</span>
          </div>
          <span class="article-list-title">Why do humans forget?</span>
        </a>
      </li>
      <li>
        <a class="article-list-item" href="/blogs/when-search-needs-to-see">
          <div class="article-list-meta">
            <span class="article-list-date">Jul 11, 2026</span>
            <span class="article-list-dot">•</span>
            <span class="article-list-category">RAG</span>
          </div>
          <span class="article-list-title">Duplicate Entry Should Be Ignored</span>
        </a>
      </li>
    </ul>
  </main>
</body>
</html>
"""

INTERNAL_META_HTML = """<!DOCTYPE html>
<html>
<head>
  <meta name="description" content="Comparing text RAG and multimodal search on the same corpus.">
</head>
<body><main><div class="markdown-body"><p>Fallback body text.</p></div></main></body>
</html>
"""

INTERNAL_DASH_META_HTML = """<!DOCTYPE html>
<html>
<head>
  <meta name="description" content="---">
</head>
<body>
  <main>
    <article class="reader">
      <header class="reader-heading"><h1>why doing hard things matter?</h1><p>---</p></header>
      <div class="markdown-body">
        <p>it’s super tempting to take the path of least resistance.</p>
      </div>
    </article>
  </main>
</body>
</html>
"""


class TestAntaripaSahaSource(unittest.TestCase):
    def test_parse_date_variants(self) -> None:
        self.assertEqual(
            parse_date("Dec 22, 2026"), datetime(2026, 12, 22, tzinfo=timezone.utc)
        )
        self.assertEqual(
            parse_date("Sept 16, 2024"), datetime(2024, 9, 16, tzinfo=timezone.utc)
        )
        self.assertEqual(
            parse_date("Sept. 5, 2024"), datetime(2024, 9, 5, tzinfo=timezone.utc)
        )
        self.assertEqual(
            parse_date("April 29, 2025"), datetime(2025, 4, 29, tzinfo=timezone.utc)
        )
        self.assertEqual(
            parse_date("July 16, 2025"), datetime(2025, 7, 16, tzinfo=timezone.utc)
        )
        self.assertEqual(
            parse_date("2026-07-11"), datetime(2026, 7, 11, tzinfo=timezone.utc)
        )
        with self.assertRaises(ValueError):
            parse_date("TBD")

    def test_parse_blog_index_dedups_and_classifies_links(self) -> None:
        title, description, entries = parse_blog_index(INDEX_HTML, BASE_URL)
        self.assertEqual(title, "Antaripa Saha")
        self.assertIn("applied AI consultant", description)
        self.assertEqual(len(entries), 5)

        self.assertEqual(
            entries[0]["link"],
            "https://www.decodingai.com/p/failure-patterns-in-ai-traces",
        )
        self.assertFalse(entries[0]["is_internal"])
        self.assertEqual(
            entries[1]["link"],
            "https://antaripasaha.com/blogs/when-search-needs-to-see",
        )
        self.assertTrue(entries[1]["is_internal"])
        self.assertEqual(entries[3]["pub_date"], datetime(2024, 9, 16, tzinfo=timezone.utc))
        self.assertEqual(entries[4]["pub_date"], datetime(2025, 4, 29, tzinfo=timezone.utc))

    def test_parse_blog_index_empty_raises(self) -> None:
        with self.assertRaises(ValueError):
            parse_blog_index("<html><body><main></main></body></html>")

    def test_parse_article_summary_handles_meta_and_placeholder_fallback(self) -> None:
        self.assertEqual(
            parse_article_summary(INTERNAL_META_HTML),
            "Comparing text RAG and multimodal search on the same corpus.",
        )
        self.assertEqual(
            parse_article_summary(INTERNAL_DASH_META_HTML),
            "it’s super tempting to take the path of least resistance.",
        )
        self.assertEqual(parse_article_summary("<html><body></body></html>"), "")

    def test_build_feed_sorts_fetches_only_internal_and_survives_failure(self) -> None:
        fetched_urls: list[str] = []
        pages = {
            BLOG_URL: INDEX_HTML,
            "https://antaripasaha.com/blogs/when-search-needs-to-see": INTERNAL_META_HTML,
            "https://antaripasaha.com/blogs/why-doing-hard-things-matter": INTERNAL_DASH_META_HTML,
        }

        def fake_fetcher(url: str) -> str:
            fetched_urls.append(url)
            if url.endswith("/why-do-humans-forget"):
                raise RuntimeError("network error")
            return pages[url]

        feed = build_feed(fetcher=fake_fetcher, max_workers=3)
        self.assertEqual(feed.id, "antaripasaha")
        self.assertEqual(feed.title, "Antaripa Saha")
        self.assertEqual(feed.link, BLOG_URL)
        self.assertEqual(feed.language, "en")

        # External links must not be fetched.
        self.assertNotIn(
            "https://www.decodingai.com/p/failure-patterns-in-ai-traces",
            fetched_urls,
        )
        self.assertNotIn(
            "https://parlance-labs.com/blog/posts/auto-evals/",
            fetched_urls,
        )

        # Sorted descending by (pub_date, link).
        self.assertEqual(
            [item.link for item in feed.items],
            [
                "https://www.decodingai.com/p/failure-patterns-in-ai-traces",
                "https://parlance-labs.com/blog/posts/auto-evals/",
                "https://antaripasaha.com/blogs/when-search-needs-to-see",
                "https://antaripasaha.com/blogs/why-do-humans-forget",
                "https://antaripasaha.com/blogs/why-doing-hard-things-matter",
            ],
        )
        self.assertEqual(
            feed.items[0].summary,
            "How to Find Failure Patterns in Your AI Traces (published on decodingai.com)",
        )
        self.assertEqual(feed.items[0].categories, ("Evals",))
        self.assertEqual(
            feed.items[2].summary,
            "Comparing text RAG and multimodal search on the same corpus.",
        )
        self.assertEqual(feed.items[3].summary, "Why do humans forget?")
        self.assertEqual(
            feed.items[4].summary,
            "it’s super tempting to take the path of least resistance.",
        )


if __name__ == "__main__":
    unittest.main()
