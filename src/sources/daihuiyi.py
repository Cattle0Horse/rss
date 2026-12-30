from collections.abc import Callable
from datetime import datetime, timedelta, timezone
from urllib.parse import urljoin

from bs4 import BeautifulSoup, Tag

from src.http_client import fetch_text
from src.models import Feed, FeedItem

SOURCE_ID = "daihuiyi"
BASE_URL = "https://daihuiyi.com"
BLOG_URL = f"{BASE_URL}/blog"
SHANGHAI_TZ = timezone(timedelta(hours=8))
LOCKED_NOTICE = "需访问密码，请前往原文页面解锁阅读"


def _meta_description(soup: BeautifulSoup) -> str:
    meta = soup.find("meta", attrs={"name": "description"})
    if isinstance(meta, Tag):
        content = meta.get("content")
        if isinstance(content, str):
            return content.strip()
    return ""


def _parse_date(raw: str) -> datetime:
    dt = datetime.strptime(raw.strip(), "%Y-%m-%d")
    return dt.replace(tzinfo=SHANGHAI_TZ)


def parse_blog_index(
    html: str, base_url: str = BASE_URL
) -> tuple[str, str, list[FeedItem]]:
    soup = BeautifulSoup(html, "html.parser")
    title = soup.title.get_text(strip=True) if soup.title else "Blog — Elise Dai"
    description = _meta_description(soup)

    anchors = soup.select('section#articles a[href^="/blog/"]')
    items: list[FeedItem] = []
    seen_hrefs: set[str] = set()

    for anchor in anchors:
        href = anchor.get("href")
        if not isinstance(href, str) or href in seen_hrefs:
            continue
        seen_hrefs.add(href)

        strong = anchor.find("strong")
        item_title = (
            strong.get_text(strip=True) if strong else anchor.get_text(strip=True)
        )
        if not item_title:
            continue

        span = anchor.find("span", recursive=False)
        category = span.get_text(strip=True) if span else ""

        time_tag = anchor.find("time", attrs={"datetime": True})
        raw_dt = time_tag.get("datetime") if isinstance(time_tag, Tag) else None
        if not isinstance(raw_dt, str):
            continue

        locked = anchor.select_one('svg[aria-label="需密码"]') is not None
        link = urljoin(base_url, href)
        items.append(
            FeedItem(
                title=item_title,
                link=link,
                guid=link,
                pub_date=_parse_date(raw_dt),
                summary=LOCKED_NOTICE if locked else "",
                categories=(category,) if category else (),
            )
        )

    if not items:
        raise ValueError("No articles found on daihuiyi blog index")

    items.sort(key=lambda item: (item.pub_date, item.link), reverse=True)
    return title, description, items


def build_feed(fetcher: Callable[[str], str] = fetch_text) -> Feed:
    index_html = fetcher(BLOG_URL)
    title, description, items = parse_blog_index(index_html, BASE_URL)
    return Feed(
        id=SOURCE_ID,
        title=title,
        link=BLOG_URL,
        description=description,
        language="zh-CN",
        items=items,
    )
