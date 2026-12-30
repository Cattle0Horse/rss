from collections.abc import Callable
from datetime import datetime, timezone
import re
import sys
from urllib.parse import urljoin, urlparse

from bs4 import BeautifulSoup, Tag

from src.http_client import fetch_text
from src.models import Feed, FeedItem

SOURCE_ID = "antaripasaha"
DEFAULT_TITLE = "Antaripa Saha"
BASE_URL = "https://antaripasaha.com"
BLOG_URL = f"{BASE_URL}/blogs"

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


def _external_notice(link: str) -> str:
    host = urlparse(link).netloc.lower().removeprefix("www.")
    return f"Published on {host}" if host else ""


def parse_blog_index(
    html: str, base_url: str = BASE_URL
) -> tuple[str, str, list[FeedItem]]:
    soup = BeautifulSoup(html, "html.parser")
    title = soup.title.get_text(strip=True) if soup.title else DEFAULT_TITLE
    title = title or DEFAULT_TITLE
    description = _meta_description(soup)

    anchors = soup.select("main a.article-list-item[href]")
    items: list[FeedItem] = []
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
        summary = "" if _is_same_site(link, base_url) else _external_notice(link)
        items.append(
            FeedItem(
                title=item_title,
                link=link,
                guid=link,
                pub_date=pub_date,
                summary=summary,
                categories=(category,) if category else (),
            )
        )

    if not items:
        raise ValueError("No articles found on antaripasaha blogs index")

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
        language="en",
        items=items,
    )
