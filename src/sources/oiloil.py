from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
import json
import sys
from collections.abc import Callable
from typing import Any
from urllib.parse import urljoin
import xml.etree.ElementTree as ET

from bs4 import BeautifulSoup, Tag

from src.http_client import fetch_text
from src.models import Feed, FeedItem

SOURCE_ID = "oiloil"
DEFAULT_TITLE = "Oil Book"
BASE_URL = "https://book.oiloil.org"
HOME_URL = f"{BASE_URL}/"
SITEMAP_URL = f"{BASE_URL}/sitemap.xml"
SECTION_PAGES: tuple[tuple[str, str], ...] = (
    ("/blog", "博客"),
    ("/articles", "实战指南"),
    ("/curated", "精选收录"),
)
SHANGHAI_TZ = timezone(timedelta(hours=8))
PREVIEW_SUFFIX = "（公开试读，完整内容请前往原文页面查看）"
SITEMAP_NS = {"sm": "http://www.sitemaps.org/schemas/sitemap/0.9"}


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
            return content.strip()
    return ""


def _parse_date(raw: str) -> datetime:
    dt = datetime.strptime(raw.strip()[:10], "%Y-%m-%d")
    return dt.replace(tzinfo=SHANGHAI_TZ)


def parse_sitemap_dates(xml_text: str) -> dict[str, str]:
    root = ET.fromstring(xml_text)
    dates: dict[str, str] = {}
    for url_el in root.findall("sm:url", SITEMAP_NS):
        loc = url_el.findtext("sm:loc", default="", namespaces=SITEMAP_NS).strip()
        lastmod = url_el.findtext("sm:lastmod", default="", namespaces=SITEMAP_NS).strip()
        if loc and lastmod:
            dates[loc.rstrip("/")] = lastmod[:10]
    return dates


def parse_section_index(
    html: str, category: str, base_url: str = BASE_URL
) -> list[dict[str, Any]]:
    soup = BeautifulSoup(html, "html.parser")
    entries: list[dict[str, Any]] = []
    seen_links: set[str] = set()

    for obj in _iter_json_ld(soup):
        obj_type = obj.get("@type")
        if obj_type == "Blog":
            raw_items = obj.get("blogPost") or []
            for item in raw_items:
                if not isinstance(item, dict):
                    continue
                url = item.get("url")
                title = (item.get("headline") or "").strip()
                if not isinstance(url, str) or not title:
                    continue
                link = _normalize_url(url, base_url)
                if link in seen_links:
                    continue
                seen_links.add(link)
                date_raw = item.get("datePublished")
                date_str = date_raw.strip()[:10] if isinstance(date_raw, str) else ""
                entries.append(
                    {
                        "link": link,
                        "title": title,
                        "category": category,
                        "date_str": date_str,
                    }
                )
        elif obj_type == "CollectionPage":
            main_entity = obj.get("mainEntity")
            if not isinstance(main_entity, dict):
                continue
            raw_items = main_entity.get("itemListElement") or []
            for item in raw_items:
                if not isinstance(item, dict):
                    continue
                url = item.get("url")
                title = (item.get("name") or "").strip()
                if not isinstance(url, str) or not title:
                    continue
                link = _normalize_url(url, base_url)
                if link in seen_links:
                    continue
                seen_links.add(link)
                entries.append(
                    {
                        "link": link,
                        "title": title,
                        "category": category,
                        "date_str": "",
                    }
                )

    if not entries:
        raise ValueError(f"No entries found on oiloil section: {category}")

    return entries


def parse_article_detail(html: str) -> dict[str, Any]:
    soup = BeautifulSoup(html, "html.parser")
    meta_desc = _meta_description(soup)

    ld_article: dict[str, Any] = {}
    for obj in _iter_json_ld(soup):
        if obj.get("@type") in ("Article", "BlogPosting"):
            ld_article = obj
            break

    title = (ld_article.get("headline") or "").strip()
    summary = (ld_article.get("description") or "").strip() or meta_desc
    date_raw = ld_article.get("datePublished")
    date_str = date_raw.strip()[:10] if isinstance(date_raw, str) else ""
    is_free = ld_article.get("isAccessibleForFree", True) is not False

    if not is_free and summary and PREVIEW_SUFFIX not in summary:
        summary = f"{summary}{PREVIEW_SUFFIX}"

    return {
        "title": title,
        "summary": summary,
        "date_str": date_str,
        "is_free": is_free,
    }


def _fetch_entry_item(
    entry: dict[str, Any], fetcher: Callable[[str], str]
) -> FeedItem | None:
    link = entry["link"]
    title = entry["title"]
    summary = ""
    date_str = entry["candidate_date"]

    try:
        detail_html = fetcher(link)
        detail = parse_article_detail(detail_html)
        title = detail["title"] or title
        summary = detail["summary"]
        date_str = detail["date_str"] or date_str
    except Exception as exc:
        print(
            f"[warn] [{SOURCE_ID}] failed to fetch {link}: {exc}",
            file=sys.stderr,
        )

    if not date_str:
        print(
            f"[warn] [{SOURCE_ID}] skipping {link}: missing publish date",
            file=sys.stderr,
        )
        return None

    return FeedItem(
        title=title,
        link=link,
        guid=link,
        pub_date=_parse_date(date_str),
        summary=summary or title,
        categories=tuple(entry["categories"]),
    )


def build_feed(
    fetcher: Callable[[str], str] = fetch_text,
    max_workers: int = 8,
    max_items: int | None = None,
) -> Feed:
    urls = [HOME_URL, SITEMAP_URL] + [
        f"{BASE_URL}{path}" for path, _ in SECTION_PAGES
    ]
    with ThreadPoolExecutor(max_workers=len(urls)) as executor:
        fetched = dict(zip(urls, executor.map(fetcher, urls), strict=True))

    home_soup = BeautifulSoup(fetched[HOME_URL], "html.parser")
    feed_title = next(
        (
            obj["name"].strip()
            for obj in _iter_json_ld(home_soup)
            if obj.get("@type") == "WebSite"
            and isinstance(obj.get("name"), str)
            and obj["name"].strip()
        ),
        DEFAULT_TITLE,
    )
    feed_description = _meta_description(home_soup)
    sitemap_dates = parse_sitemap_dates(fetched[SITEMAP_URL])

    merged: dict[str, dict[str, Any]] = {}
    for path, category in SECTION_PAGES:
        section_html = fetched[f"{BASE_URL}{path}"]
        for entry in parse_section_index(section_html, category, BASE_URL):
            link = entry["link"]
            if link not in merged:
                candidate_date = entry["date_str"] or sitemap_dates.get(link, "")
                merged[link] = {
                    "link": link,
                    "title": entry["title"],
                    "categories": [category],
                    "candidate_date": candidate_date,
                }
            else:
                if category not in merged[link]["categories"]:
                    merged[link]["categories"].append(category)
                if not merged[link]["candidate_date"] and entry["date_str"]:
                    merged[link]["candidate_date"] = entry["date_str"]

    candidates = sorted(
        merged.values(),
        key=lambda e: (e["candidate_date"], e["link"]),
        reverse=True,
    )
    if max_items is not None:
        candidates = candidates[: max(1, max_items)]

    with ThreadPoolExecutor(max_workers=max(1, max_workers)) as executor:
        results = list(
            executor.map(lambda entry: _fetch_entry_item(entry, fetcher), candidates)
        )

    items = [item for item in results if item is not None]
    items.sort(key=lambda item: (item.pub_date, item.link), reverse=True)

    return Feed(
        id=SOURCE_ID,
        title=feed_title,
        link=HOME_URL,
        description=feed_description,
        language="zh-CN",
        items=items,
    )
