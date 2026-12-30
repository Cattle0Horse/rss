from collections.abc import Callable
from dataclasses import replace
from datetime import datetime, timedelta, timezone
import json
import re
from typing import Any

from bs4 import BeautifulSoup, Tag

from src.http_client import fetch_text
from src.models import Feed, FeedItem

SOURCE_ID = "manus"
DEFAULT_TITLE = "博客 - Manus"
BASE_URL = "https://manus.im"
BLOG_URL = f"{BASE_URL}/zh-cn/blog"
SHANGHAI_TZ = timezone(timedelta(hours=8))

_NEXT_F_PUSH_MARKER = "self.__next_f.push("
_BLOG_RESPONSE_RE = re.compile(
    r'\{\s*"\$typeName"\s*:\s*"operation\.v1\.ListHomePageBlogV2Response"'
)
_FLIGHT_TEXT_HEADER_RE = re.compile(rb"([0-9a-fA-F]+):T([0-9a-fA-F]+),")


def _clean_text(text: str) -> str:
    return " ".join(text.split())


def _meta_description(soup: BeautifulSoup) -> str:
    meta = soup.find("meta", attrs={"name": "description"})
    if isinstance(meta, Tag):
        content = meta.get("content")
        if isinstance(content, str):
            return _clean_text(content)
    return ""


def _extract_flight_stream(html: str) -> str:
    # Next.js App Router serializes Server Component payloads into one or more
    # `self.__next_f.push([1, "..."])` calls; decoding via raw_decode avoids
    # brittle regexes over escaped quotes inside large HTML documents.
    decoder = json.JSONDecoder()
    chunks: list[str] = []
    pos = 0
    while True:
        idx = html.find(_NEXT_F_PUSH_MARKER, pos)
        if idx == -1:
            break
        start = idx + len(_NEXT_F_PUSH_MARKER)
        try:
            payload, end = decoder.raw_decode(html, start)
        except json.JSONDecodeError:
            pos = start
            continue
        if (
            isinstance(payload, list)
            and len(payload) >= 2
            and payload[0] == 1
            and isinstance(payload[1], str)
        ):
            chunks.append(payload[1])
        pos = end
    return "".join(chunks)


def _parse_flight_text_chunks(flight_stream: str) -> dict[str, str]:
    # React Flight hoists long strings into length-prefixed UTF-8 rows
    # (`<hex_id>:T<hex_byte_len>,<bytes>`) with no trailing newline delimiter.
    raw = flight_stream.encode("utf-8")
    text_chunks: dict[str, str] = {}
    pos = 0
    length = len(raw)

    while pos < length:
        header_match = _FLIGHT_TEXT_HEADER_RE.match(raw, pos)
        if header_match:
            chunk_id = header_match.group(1).decode("ascii")
            byte_len = int(header_match.group(2), 16)
            data_start = header_match.end()
            data_end = data_start + byte_len
            if data_end > length:
                break
            text_chunks[chunk_id] = raw[data_start:data_end].decode(
                "utf-8", errors="replace"
            )
            pos = data_end
            continue

        newline = raw.find(b"\n", pos)
        if newline == -1:
            break
        pos = newline + 1

    return text_chunks


def _resolve_flight_str(value: Any, text_chunks: dict[str, str]) -> str:
    if not isinstance(value, str):
        return ""
    if value.startswith("$$"):
        return value[1:]
    if value.startswith("$"):
        resolved = text_chunks.get(value[1:])
        if resolved is not None:
            return resolved
    return value


def _parse_proto_timestamp(value: Any) -> datetime | None:
    if not isinstance(value, dict):
        return None
    raw_seconds = value.get("seconds")
    if isinstance(raw_seconds, int):
        seconds = raw_seconds
    elif isinstance(raw_seconds, str):
        # React Flight encodes BigInt protobuf seconds as "$n<unix_seconds>".
        digits = raw_seconds.removeprefix("$n").strip()
        if not digits.lstrip("-").isdigit():
            return None
        seconds = int(digits)
    else:
        return None
    return datetime.fromtimestamp(seconds, tz=SHANGHAI_TZ)


def _is_chinese_locale(locale: str) -> bool:
    return locale.lower().startswith("zh")


def parse_blog_index(
    html: str, blog_url: str = BLOG_URL
) -> tuple[str, str, list[FeedItem]]:
    soup = BeautifulSoup(html, "html.parser")
    raw_title = soup.title.get_text(strip=True) if soup.title else ""
    feed_title = _clean_text(raw_title) or DEFAULT_TITLE
    feed_description = _meta_description(soup)

    flight_stream = _extract_flight_stream(html)
    match = _BLOG_RESPONSE_RE.search(flight_stream)
    if match is None:
        raise ValueError("Missing ListHomePageBlogV2Response in Manus blog RSC payload")

    try:
        response, _ = json.JSONDecoder().raw_decode(flight_stream, match.start())
    except json.JSONDecodeError as exc:
        raise ValueError(
            "Invalid ListHomePageBlogV2Response JSON in Manus blog RSC payload"
        ) from exc

    text_chunks = _parse_flight_text_chunks(flight_stream)
    link_prefix = blog_url.rstrip("/")
    merged: dict[str, tuple[FeedItem, str]] = {}

    for group in response.get("groups") or []:
        if not isinstance(group, dict):
            continue
        group_kind_name = _clean_text(
            _resolve_flight_str(group.get("kindName"), text_chunks)
        )

        for blog in group.get("blogs") or []:
            if not isinstance(blog, dict):
                continue
            record_uid = _resolve_flight_str(
                blog.get("recordUid"), text_chunks
            ).strip()
            title = _clean_text(_resolve_flight_str(blog.get("title"), text_chunks))
            pub_date = _parse_proto_timestamp(blog.get("createdAt"))
            if not record_uid or not title or pub_date is None:
                continue

            desc = _clean_text(_resolve_flight_str(blog.get("desc"), text_chunks))
            locale = _clean_text(_resolve_flight_str(blog.get("locale"), text_chunks))
            category = (
                _clean_text(_resolve_flight_str(blog.get("kindName"), text_chunks))
                or group_kind_name
            )
            link = f"{link_prefix}/{record_uid}"
            candidate = FeedItem(
                title=title,
                link=link,
                guid=link,
                pub_date=pub_date,
                summary=desc or title,
                categories=(category,) if category else (),
            )

            existing = merged.get(record_uid)
            if existing is None:
                merged[record_uid] = (candidate, locale)
                continue

            current_item, current_locale = existing
            categories = (
                (*current_item.categories, category)
                if category and category not in current_item.categories
                else current_item.categories
            )

            # Prefer Chinese over non-Chinese if the same recordUid appears twice.
            if not _is_chinese_locale(current_locale) and _is_chinese_locale(locale):
                merged[record_uid] = (
                    replace(candidate, categories=categories),
                    locale,
                )
            elif categories != current_item.categories:
                merged[record_uid] = (
                    replace(current_item, categories=categories),
                    current_locale,
                )

    if not merged:
        raise ValueError("No blog entries found in Manus RSC payload")

    items = sorted(
        (item for item, _ in merged.values()),
        key=lambda item: (item.pub_date, item.link),
        reverse=True,
    )
    return feed_title, feed_description, items


def build_feed(fetcher: Callable[[str], str] = fetch_text) -> Feed:
    # Manus's /zh-cn/blog RSC payload already returns zh-CN articles and falls
    # back to locale="en" for posts without a Chinese translation.
    index_html = fetcher(BLOG_URL)
    title, description, items = parse_blog_index(index_html, BLOG_URL)
    return Feed(
        id=SOURCE_ID,
        title=title,
        link=BLOG_URL,
        description=description,
        language="zh-CN",
        items=items,
    )
