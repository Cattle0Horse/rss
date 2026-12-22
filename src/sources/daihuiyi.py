from concurrent.futures import ThreadPoolExecutor
import sys
from collections.abc import Callable
from datetime import datetime, timedelta, timezone
from typing import Any
from urllib.parse import urljoin

from bs4 import BeautifulSoup, Tag

from src.http_client import fetch_text
from src.models import Feed, FeedItem

SOURCE_ID = "daihuiyi"
BASE_URL = "https://daihuiyi.com"
BLOG_URL = f"{BASE_URL}/blog"
SHANGHAI_TZ = timezone(timedelta(hours=8))
LOCKED_SUFFIX = "（需访问密码，请前往原文页面解锁阅读）"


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
) -> tuple[str, str, list[dict[str, Any]]]:
    soup = BeautifulSoup(html, "html.parser")
    title = soup.title.get_text(strip=True) if soup.title else "Blog — Elise Dai"
    description = _meta_description(soup)

    anchors = soup.select('section#articles a[href^="/blog/"]')
    entries: list[dict[str, Any]] = []
    seen_hrefs: set[str] = set()

    for anchor in anchors:
        href = anchor.get("href")
        if not isinstance(href, str) or href in seen_hrefs:
            continue
        seen_hrefs.add(href)

        strong = anchor.find("strong")
        item_title = strong.get_text(strip=True) if strong else anchor.get_text(strip=True)
        if not item_title:
            continue

        span = anchor.find("span", recursive=False)
        category = span.get_text(strip=True) if span else ""

        time_tag = anchor.find("time", attrs={"datetime": True})
        raw_dt = time_tag.get("datetime") if isinstance(time_tag, Tag) else None
        if not isinstance(raw_dt, str):
            continue
        pub_date = _parse_date(raw_dt)

        locked = anchor.select_one('svg[aria-label="需密码"]') is not None

        entries.append(
            {
                "link": urljoin(base_url, href),
                "title": item_title,
                "category": category,
                "pub_date": pub_date,
                "locked": locked,
            }
        )

    if not entries:
        raise ValueError("No articles found on daihuiyi blog index")

    return title, description, entries


def parse_article_summary(html: str) -> str:
    soup = BeautifulSoup(html, "html.parser")
    return _meta_description(soup)


def _fetch_entry_item(
    entry: dict[str, Any], fetcher: Callable[[str], str]
) -> FeedItem:
    link = entry["link"]
    title = entry["title"]
    summary = ""
    try:
        detail_html = fetcher(link)
        summary = parse_article_summary(detail_html)
    except Exception as exc:
        print(
            f"[warn] [{SOURCE_ID}] failed to fetch {link}: {exc}",
            file=sys.stderr,
        )

    if not summary:
        summary = title
    if entry["locked"] and LOCKED_SUFFIX not in summary:
        summary = f"{summary}{LOCKED_SUFFIX}"

    categories = (entry["category"],) if entry["category"] else ()
    return FeedItem(
        title=title,
        link=link,
        guid=link,
        pub_date=entry["pub_date"],
        summary=summary,
        categories=categories,
    )


def build_feed(
    fetcher: Callable[[str], str] = fetch_text, max_workers: int = 4
) -> Feed:
    index_html = fetcher(BLOG_URL)
    title, description, entries = parse_blog_index(index_html, BASE_URL)

    with ThreadPoolExecutor(max_workers=max(1, max_workers)) as executor:
        items = list(
            executor.map(lambda entry: _fetch_entry_item(entry, fetcher), entries)
        )

    items.sort(key=lambda item: item.pub_date, reverse=True)
    return Feed(
        id=SOURCE_ID,
        title=title,
        link=BLOG_URL,
        description=description,
        language="zh-CN",
        items=items,
    )
