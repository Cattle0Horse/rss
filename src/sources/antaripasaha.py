from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
import re
import sys
from typing import Any
from urllib.parse import urljoin, urlparse

from bs4 import BeautifulSoup, Tag

from src.http_client import fetch_text
from src.models import Feed, FeedItem

SOURCE_ID = "antaripasaha"
DEFAULT_TITLE = "Antaripa Saha"
BASE_URL = "https://antaripasaha.com"
BLOG_URL = f"{BASE_URL}/blogs"
FALLBACK_SUMMARY_MAX_CHARS = 400

_MONTHS: dict[str, int] = {
    "jan": 1,
    "january": 1,
    "feb": 2,
    "february": 2,
    "mar": 3,
    "march": 3,
    "apr": 4,
    "april": 4,
    "may": 5,
    "jun": 6,
    "june": 6,
    "jul": 7,
    "july": 7,
    "aug": 8,
    "august": 8,
    "sep": 9,
    "sept": 9,
    "september": 9,
    "oct": 10,
    "october": 10,
    "nov": 11,
    "november": 11,
    "dec": 12,
    "december": 12,
}
_ISO_DATE_RE = re.compile(r"^(\d{4})-(\d{2})-(\d{2})(?:$|[T\s])")
_ENGLISH_DATE_RE = re.compile(r"^([A-Za-z]+)\.?\s+(\d{1,2}),?\s+(\d{4})$")


def _clean_text(text: str) -> str:
    return " ".join(text.split())


def _is_meaningful(text: str) -> bool:
    return any(ch.isalnum() for ch in text)


def _truncate_text(text: str, max_chars: int = FALLBACK_SUMMARY_MAX_CHARS) -> str:
    if len(text) <= max_chars:
        return text
    clipped = text[: max_chars - 1].rsplit(" ", 1)[0].rstrip(" ,;:-")
    return f"{clipped or text[: max_chars - 1]}…"


def _meta_content(soup: BeautifulSoup, attrs: dict[str, str]) -> str:
    meta = soup.find("meta", attrs=attrs)
    if isinstance(meta, Tag):
        content = meta.get("content")
        if isinstance(content, str):
            return _clean_text(content)
    return ""


def _meta_description(soup: BeautifulSoup) -> str:
    for attrs in ({"name": "description"}, {"property": "og:description"}):
        value = _meta_content(soup, attrs)
        if value:
            return value
    return ""


def parse_date(raw: str) -> datetime:
    cleaned = _clean_text(raw)
    iso_match = _ISO_DATE_RE.match(cleaned)
    if iso_match:
        year, month, day = (int(part) for part in iso_match.groups())
        return datetime(year, month, day, tzinfo=timezone.utc)

    eng_match = _ENGLISH_DATE_RE.match(cleaned)
    if eng_match:
        month_name, day_str, year_str = eng_match.groups()
        month = _MONTHS.get(month_name.lower())
        if month is not None:
            return datetime(int(year_str), month, int(day_str), tzinfo=timezone.utc)

    raise ValueError(f"Unsupported date format: {raw!r}")


def _is_same_site(url: str, base_url: str = BASE_URL) -> bool:
    host = urlparse(url).netloc.lower().removeprefix("www.")
    base_host = urlparse(base_url).netloc.lower().removeprefix("www.")
    return bool(host) and host == base_host


def _external_summary(title: str, link: str) -> str:
    host = urlparse(link).netloc.lower().removeprefix("www.")
    if host:
        return f"{title} (published on {host})"
    return title


def parse_blog_index(
    html: str, base_url: str = BASE_URL
) -> tuple[str, str, list[dict[str, Any]]]:
    soup = BeautifulSoup(html, "html.parser")
    title = soup.title.get_text(strip=True) if soup.title else DEFAULT_TITLE
    title = title or DEFAULT_TITLE
    description = _meta_description(soup)

    anchors = soup.select("main a.article-list-item[href]")
    entries: list[dict[str, Any]] = []
    seen_links: set[str] = set()

    for anchor in anchors:
        href = anchor.get("href")
        if not isinstance(href, str) or not href.strip():
            continue
        link = urljoin(base_url, href.strip())
        if link in seen_links:
            continue

        title_el = anchor.select_one(".article-list-title")
        item_title = _clean_text(
            title_el.get_text(" ", strip=True)
            if title_el
            else anchor.get_text(" ", strip=True)
        )
        if not item_title:
            continue

        date_el = anchor.select_one(".article-list-date") or anchor.find("time")
        raw_date = date_el.get_text(" ", strip=True) if date_el else ""
        if not raw_date:
            continue
        try:
            pub_date = parse_date(raw_date)
        except ValueError as exc:
            print(
                f"[warn] [{SOURCE_ID}] skipping {link}: {exc}",
                file=sys.stderr,
            )
            continue

        cat_el = anchor.select_one(".article-list-category")
        category = _clean_text(cat_el.get_text(" ", strip=True)) if cat_el else ""

        seen_links.add(link)
        entries.append(
            {
                "link": link,
                "title": item_title,
                "category": category,
                "pub_date": pub_date,
                "is_internal": _is_same_site(link, base_url),
            }
        )

    if not entries:
        raise ValueError("No articles found on antaripasaha blogs index")

    return title, description, entries


def parse_article_summary(html: str) -> str:
    soup = BeautifulSoup(html, "html.parser")
    meta_desc = _meta_description(soup)
    if _is_meaningful(meta_desc):
        return meta_desc

    containers = soup.select(".markdown-body") or [
        el for el in (soup.find("article"), soup.find("main")) if el is not None
    ]
    for container in containers:
        for paragraph in container.find_all("p"):
            text = _clean_text(paragraph.get_text(" ", strip=True))
            if _is_meaningful(text):
                return _truncate_text(text)

    return ""


def _build_entry_item(
    entry: dict[str, Any], fetcher: Callable[[str], str]
) -> FeedItem:
    link = entry["link"]
    title = entry["title"]

    if entry["is_internal"]:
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
    else:
        summary = _external_summary(title, link)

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
            executor.map(lambda entry: _build_entry_item(entry, fetcher), entries)
        )

    items.sort(key=lambda item: (item.pub_date, item.link), reverse=True)
    return Feed(
        id=SOURCE_ID,
        title=title,
        link=BLOG_URL,
        description=description,
        language="en",
        items=items,
    )
