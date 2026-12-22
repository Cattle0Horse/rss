import unittest
import xml.etree.ElementTree as ET
from datetime import datetime, timedelta, timezone

from src.models import Feed, FeedItem
from src.rss import render_index_html, render_rss

CONTENT_NS = "{http://purl.org/rss/1.0/modules/content/}"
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
                    content_html="<p>Hello</p>",
                    categories=("Cat A",),
                ),
                FeedItem(
                    title="Newer Post & More",
                    link="https://example.com/blog/newer",
                    guid="https://example.com/blog/newer",
                    pub_date=datetime(2026, 2, 10, 0, 0, tzinfo=tz),
                    summary="Newer summary",
                    content_html="<p>CDATA edge: ]]> works</p>",
                    categories=("Cat B", "Cat C"),
                ),
            ],
        )

    def test_render_rss_valid_xml_and_metadata(self) -> None:
        xml_text = render_rss(
            self.feed, self_url="https://user.github.io/rss/demo.xml"
        )
        root = ET.fromstring(xml_text)
        channel = root.find("channel")
        assert channel is not None

        self.assertEqual(channel.findtext("title"), "Demo & <Feed>")
        self.assertEqual(channel.findtext("link"), "https://example.com/blog")
        atom_link = channel.find(f"{ATOM_NS}link")
        assert atom_link is not None
        self.assertEqual(atom_link.attrib["href"], "https://user.github.io/rss/demo.xml")

        # lastBuildDate is deterministic and matches the latest item's pubDate
        expected_build_date = "Tue, 10 Feb 2026 00:00:00 +0800"
        self.assertEqual(channel.findtext("lastBuildDate"), expected_build_date)

        items = channel.findall("item")
        self.assertEqual(len(items), 2)
        self.assertEqual(
            items[1].findtext(f"{CONTENT_NS}encoded"),
            "<p>CDATA edge: ]]> works</p>",
        )
        self.assertEqual(
            [cat.text for cat in items[1].findall("category")],
            ["Cat B", "Cat C"],
        )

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
