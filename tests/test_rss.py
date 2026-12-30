import unittest
import xml.etree.ElementTree as ET
from datetime import datetime, timedelta, timezone

from src.models import Feed, FeedItem
from src.rss import render_index_html, render_rss

ATOM_NS = "{http://www.w3.org/2005/Atom}"


class TestRssRendering(unittest.TestCase):
    def setUp(self) -> None:
        tz = timezone(timedelta(hours=8))
        self.feed = Feed(
            id="demo",
            title="Demo & <Feed>",
            link="https://example.com/blog",
            description="Sample description with <tags> & stuff",
            items=[
                FeedItem(
                    title="Older Post",
                    link="https://example.com/blog/older",
                    guid="https://example.com/blog/older",
                    pub_date=datetime(2026, 1, 1, 0, 0, tzinfo=tz),
                    summary="Older summary",
                    categories=("Cat A",),
                ),
                FeedItem(
                    title="Newer Post & More",
                    link="https://example.com/blog/newer",
                    guid="https://example.com/blog/newer",
                    pub_date=datetime(2026, 2, 10, 0, 0, tzinfo=tz),
                    summary="Newer summary & <details>",
                    categories=("Cat B", "Cat C"),
                ),
            ],
        )

    def test_render_rss_valid_xml_without_content_encoded(self) -> None:
        xml_text = render_rss(
            self.feed, self_url="https://user.github.io/rss/demo.xml"
        )
        self.assertNotIn("content:encoded", xml_text)
        self.assertNotIn("xmlns:content", xml_text)

        root = ET.fromstring(xml_text)
        channel = root.find("channel")
        assert channel is not None

        self.assertEqual(channel.findtext("title"), "Demo & <Feed>")
        self.assertEqual(channel.findtext("link"), "https://example.com/blog")
        atom_link = channel.find(f"{ATOM_NS}link")
        assert atom_link is not None
        self.assertEqual(atom_link.attrib["href"], "https://user.github.io/rss/demo.xml")

        expected_build_date = "Tue, 10 Feb 2026 00:00:00 +0800"
        self.assertEqual(channel.findtext("lastBuildDate"), expected_build_date)

        items = channel.findall("item")
        self.assertEqual(len(items), 2)
        self.assertEqual(
            items[1].findtext("description"),
            "Newer summary & <details>",
        )
        self.assertEqual(
            [cat.text for cat in items[1].findall("category")],
            ["Cat B", "Cat C"],
        )

    def test_render_rss_omits_empty_description(self) -> None:
        feed = Feed(
            id="demo",
            title="Demo",
            link="https://example.com/blog",
            description="Desc",
            items=[
                FeedItem(
                    title="Title Only Post",
                    link="https://example.com/blog/title-only",
                    guid="https://example.com/blog/title-only",
                    pub_date=datetime(2026, 2, 10, 0, 0, tzinfo=timezone(timedelta(hours=8))),
                    summary="",
                )
            ],
        )
        root = ET.fromstring(render_rss(feed))
        item = root.find("channel/item")
        assert item is not None
        self.assertIsNone(item.find("description"))

    def test_render_rss_deterministic_across_calls(self) -> None:
        first = render_rss(self.feed)
        second = render_rss(self.feed)
        self.assertEqual(first, second)

    def test_render_index_html_lists_feeds(self) -> None:
        html = render_index_html(
            [self.feed], base_url="https://user.github.io/rss"
        )
        self.assertIn("https://user.github.io/rss/demo.xml", html)
        self.assertIn("Demo &amp; &lt;Feed&gt;", html)
        self.assertIn("2026-02-10", html)
        self.assertIn('rel="alternate"', html)


if __name__ == "__main__":
    unittest.main()
