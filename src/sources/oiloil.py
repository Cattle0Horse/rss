from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
import json
import re
import sys
from typing import Any
from urllib.parse import urljoin

from bs4 import BeautifulSoup, Tag

from src.http_client import fetch_text
from src.models import Feed, FeedItem
from src.next_rsc import (
    extract_flight_stream,
    parse_flight_text_chunks,
    resolve_flight_str,
)

SOURCE_ID = "oiloil"
DEFAULT_TITLE = "Oil Book"
BASE_URL = "https://book.oiloil.org"
HOME_URL = f"{BASE_URL}/"
SECTION_PAGES: tuple[tuple[str, str], ...] = (
    ("/blog", "博客"),
    ("/articles", "实战指南"),
    ("/curated", "精选收录"),
)
KIND_CATEGORIES: dict[str, str] = {
    "blog": "博客",
    "course": "实战指南",
    "curated": "精选收录",
}
SHANGHAI_TZ = timezone(timedelta(hours=8))
PREVIEW_NOTICE = "公开试读，完整内容请前往原文页面查看"
PREVIEW_SUFFIX = f"（{PREVIEW_NOTICE}）"

_SEARCH_CATALOG_RE = re.compile(r'"searchCatalogItems"\s*:\s*\[')
_RSC_ITEMS_RE = re.compile(r'"items"\s*:\s*\[')
_ISO_DATE_RE = re.compile(r"^\d{4}-\d{2}-\d{2}")


def _clean_text(text: str) -> str:
    return " ".join(text.split())


def _normalize_url(url: str, base_url: str) -> str:
    return urljoin(base_url, url.strip()).rstrip("/")


def _iter_json_ld(soup: BeautifulSoup) -> list[dict[str, Any]]:
    objects: list[dict[str, Any]] = []
    for script in soup.find_all("script", attrs={"type": "application/ld+json"}):
        raw = script.get_text(strip=True)
        if not raw:
            continue
        try:
            data = json.loads(raw)
        except json.JSONDecodeError:
            continue
        if isinstance(data, list):
            objects.extend(item for item in data if isinstance(item, dict))
        elif isinstance(data, dict):
            objects.append(data)
    return objects


def _meta_description(soup: BeautifulSoup) -> str:
    meta = soup.find("meta", attrs={"name": "description"})
    if isinstance(meta, Tag):
        content = meta.get("content")
        if isinstance(content, str):
            return _clean_text(content)
    return ""


def _parse_date(raw: str) -> datetime:
    dt = datetime.strptime(raw.strip()[:10], "%Y-%m-%d")
    return dt.replace(tzinfo=SHANGHAI_TZ)


def parse_catalog(
    html: str, base_url: str = BASE_URL
) -> tuple[str, str, list[dict[str, Any]]]:
    soup = BeautifulSoup(html, "html.parser")
    feed_title = next(
        (
            _clean_text(obj["name"])
            for obj in _iter_json_ld(soup)
            if obj.get("@type") == "WebSite"
            and isinstance(obj.get("name"), str)
            and obj["name"].strip()
        ),
        DEFAULT_TITLE,
    )
    feed_description = _meta_description(soup)

    flight_stream = extract_flight_stream(html)
    match = _SEARCH_CATALOG_RE.search(flight_stream)
    if match is None:
        raise ValueError("Missing searchCatalogItems in oiloil RSC payload")

    try:
        raw_items, _ = json.JSONDecoder().raw_decode(flight_stream, match.end() - 1)
    except json.JSONDecodeError as exc:
        raise ValueError("Invalid searchCatalogItems JSON in oiloil RSC payload") from exc

    text_chunks = parse_flight_text_chunks(flight_stream)
    entries: list[dict[str, Any]] = []
    seen_links: set[str] = set()

    for raw in raw_items:
        if not isinstance(raw, dict):
            continue
        raw_url = resolve_flight_str(raw.get("url"), text_chunks).strip()
        title = _clean_text(resolve_flight_str(raw.get("title"), text_chunks))
        if not raw_url or not title:
            continue
        link = _normalize_url(raw_url, base_url)
        if link in seen_links:
            continue
        seen_links.add(link)

        excerpt = _clean_text(resolve_flight_str(raw.get("excerpt"), text_chunks))
        kind = _clean_text(resolve_flight_str(raw.get("kind"), text_chunks))
        access = _clean_text(resolve_flight_str(raw.get("access"), text_chunks))
        is_free = access.lower() != "paid"

        if is_free:
            summary = excerpt
        elif excerpt:
            summary = (
                excerpt if PREVIEW_SUFFIX in excerpt else f"{excerpt}{PREVIEW_SUFFIX}"
            )
        else:
            summary = PREVIEW_NOTICE

        entries.append(
            {
                "link": link,
                "title": title,
                "summary": summary,
                "category": KIND_CATEGORIES.get(kind, ""),
            }
        )

    if not entries:
        raise ValueError("No catalog entries found in oiloil RSC payload")

    return feed_title, feed_description, entries


def parse_section_dates(
    html: str, category: str, base_url: str = BASE_URL
) -> dict[str, str]:
    dates: dict[str, str] = {}

    soup = BeautifulSoup(html, "html.parser")
    for obj in _iter_json_ld(soup):
        if obj.get("@type") != "Blog":
            continue
        for post in obj.get("blogPost") or []:
            if not isinstance(post, dict):
                continue
            url = post.get("url")
            date_raw = post.get("datePublished")
            if (
                isinstance(url, str)
                and isinstance(date_raw, str)
                and _ISO_DATE_RE.match(date_raw.strip())
            ):
                dates[_normalize_url(url, base_url)] = date_raw.strip()[:10]

    flight_stream = extract_flight_stream(html)
    if flight_stream:
        text_chunks = parse_flight_text_chunks(flight_stream)
        decoder = json.JSONDecoder()
        for match in _RSC_ITEMS_RE.finditer(flight_stream):
            try:
                raw_items, _ = decoder.raw_decode(flight_stream, match.end() - 1)
            except json.JSONDecodeError:
                continue
            for item in raw_items:
                if not isinstance(item, dict):
                    continue
                slug = resolve_flight_str(item.get("slug"), text_chunks).strip()
                date_raw = resolve_flight_str(item.get("date"), text_chunks).strip()
                if slug and _ISO_DATE_RE.match(date_raw):
                    link = _normalize_url(f"/articles/{slug}", base_url)
                    dates.setdefault(link, date_raw[:10])

    if not dates:
        raise ValueError(f"No dated entries found on oiloil section: {category}")

    return dates


def build_feed(fetcher: Callable[[str], str] = fetch_text) -> Feed:
    urls = [HOME_URL] + [f"{BASE_URL}{path}" for path, _ in SECTION_PAGES]
    with ThreadPoolExecutor(max_workers=len(urls)) as executor:
        fetched = dict(zip(urls, executor.map(fetcher, urls), strict=True))

    feed_title, feed_description, catalog_entries = parse_catalog(
        fetched[HOME_URL], BASE_URL
    )

    dates_by_link: dict[str, str] = {}
    categories_by_link: dict[str, list[str]] = {}
    for path, category in SECTION_PAGES:
        section_dates = parse_section_dates(
            fetched[f"{BASE_URL}{path}"], category, BASE_URL
        )
        for link, date_str in section_dates.items():
            dates_by_link.setdefault(link, date_str)
            cats = categories_by_link.setdefault(link, [])
            if category not in cats:
                cats.append(category)

    items: list[FeedItem] = []
    for entry in catalog_entries:
        link = entry["link"]
        date_str = dates_by_link.get(link)
        if not date_str:
            print(
                f"[warn] [{SOURCE_ID}] skipping {link}: missing publish date",
                file=sys.stderr,
            )
            continue

        categories = list(categories_by_link.get(link, ()))
        if entry["category"] and entry["category"] not in categories:
            categories.append(entry["category"])

        items.append(
            FeedItem(
                title=entry["title"],
                link=link,
                guid=link,
                pub_date=_parse_date(date_str),
                summary=entry["summary"],
                categories=tuple(categories),
            )
        )

    items.sort(key=lambda item: (item.pub_date, item.link), reverse=True)
    return Feed(
        id=SOURCE_ID,
        title=feed_title,
        link=HOME_URL,
        description=feed_description,
        language="zh-CN",
        items=items,
    )
