from concurrent.futures import ThreadPoolExecutor
import sys
from collections.abc import Callable
from datetime import datetime, timedelta, timezone
from html import escape as html_escape
from typing import Any
from urllib.parse import urljoin

from bs4 import BeautifulSoup, Tag

from src.html_utils import clean_and_absolutize
from src.http_client import fetch_text
from src.models import Feed, FeedItem

SOURCE_ID = "daihuiyi"
BASE_URL = "https://daihuiyi.com"
BLOG_URL = f"{BASE_URL}/blog"
SHANGHAI_TZ = timezone(timedelta(hours=8))
LOCKED_NOTICE = "<em>该文章需访问密码，请前往原文页面解锁阅读。</em>"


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


def parse_article_detail(html: str, base_url: str = BASE_URL) -> tuple[str, str]:
    soup = BeautifulSoup(html, "html.parser")
    summary = _meta_description(soup)

    article = soup.find("article")
    has_password_gate = soup.select_one('input[type="password"]') is not None
    if not isinstance(article, Tag) or has_password_gate:
        parts = []
        if summary:
            parts.append(f"<p>{html_escape(summary)}</p>")
        parts.append(f"<p>{LOCKED_NOTICE}</p>")
        return summary, "\n".join(parts)

    content_parts: list[str] = []

    hero_figure = article.select_one("header figure")
    if isinstance(hero_figure, Tag):
        hero_html = clean_and_absolutize(hero_figure, base_url, include_root=True)
        if hero_html:
            content_parts.append(hero_html)

    body_div = article.find("div", recursive=False)
    if not isinstance(body_div, Tag):
        body_div = article.select_one('div[class*="articleBody"]')

    if isinstance(body_div, Tag):
        body_html = clean_and_absolutize(body_div, base_url)
        if body_html:
            content_parts.append(body_html)

    content_html = "\n".join(content_parts)
    return summary, content_html


def _fetch_entry_item(
    entry: dict[str, Any], fetcher: Callable[[str], str]
) -> FeedItem:
    link = entry["link"]
    summary = ""
    content_html = ""
    try:
        detail_html = fetcher(link)
        summary, content_html = parse_article_detail(detail_html, BASE_URL)
    except Exception as exc:
        print(
            f"[warn] [{SOURCE_ID}] failed to fetch {link}: {exc}",
            file=sys.stderr,
        )
        if entry["locked"]:
            content_html = f"<p>{LOCKED_NOTICE}</p>"

    categories = (entry["category"],) if entry["category"] else ()
    return FeedItem(
        title=entry["title"],
        link=link,
        guid=link,
        pub_date=entry["pub_date"],
        summary=summary or entry["title"],
        content_html=content_html,
        categories=categories,
    )


def build_feed(
    fetcher: Callable[[str], str] = fetch_text, max_workers: int = 4
) -> Feed:
    index_html = fetcher(BLOG_URL)
    title, description, entries = parse_blog_index(index_html, BASE_URL)

    with ThreadPoolExecutor(max_workers=max(1, max_workers)) as executor:
        items = list(executor.map(lambda entry: _fetch_entry_item(entry, fetcher), entries))

    items.sort(key=lambda item: item.pub_date, reverse=True)
    return Feed(
        id=SOURCE_ID,
        title=title,
        link=BLOG_URL,
        description=description,
        language="zh-CN",
        items=items,
    )
