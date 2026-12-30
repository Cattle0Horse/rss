from datetime import datetime, timedelta, timezone
import json
import unittest

from src.sources.manus import (
    BLOG_URL,
    build_feed,
    parse_blog_index,
)

SHANGHAI_TZ = timezone(timedelta(hours=8))


def _build_next_html(
    *,
    title: str,
    description: str,
    flight_chunks: list[str],
    extra_pushes: list[str] | None = None,
) -> str:
    scripts = [f"<script>self.__next_f.push({p})</script>" for p in (extra_pushes or [])]
    for chunk in flight_chunks:
        scripts.append(
            f"<script>self.__next_f.push({json.dumps([1, chunk], ensure_ascii=False)})</script>"
        )
    return (
        "<!DOCTYPE html>"
        "<html>"
        f"<head><title>{title}</title>"
        f'<meta name="description" content="{description}"></head>'
        f"<body>{''.join(scripts)}</body>"
        "</html>"
    )


def _blog_obj(
    *,
    uid: str,
    title: str,
    desc: str,
    locale: str,
    kind: str,
    kind_name: str,
    seconds: str | int,
) -> dict[str, object]:
    return {
        "$typeName": "operation.v1.HomePageBlogI18n",
        "id": "$n0",
        "recordUid": uid,
        "title": title,
        "desc": desc,
        "locale": locale,
        "kind": kind,
        "kindName": kind_name,
        "createdAt": {
            "$typeName": "google.protobuf.Timestamp",
            "seconds": seconds,
            "nanos": 0,
        },
    }


def _index_html() -> str:
    hoisted_desc = "这是被 React Flight 提升到独立 T 块中的长摘要，包含多字节中文字符。"
    hoisted_bytes = hoisted_desc.encode("utf-8")
    response = {
        "$typeName": "operation.v1.ListHomePageBlogV2Response",
        "groups": [
            {
                "$typeName": "operation.v1.HomePageBlogGroup",
                "kind": "ENGINEERING",
                "kindName": "工程",
                "blogs": [
                    _blog_obj(
                        uid="both-zh-and-en",
                        title="English Copy Appearing First",
                        desc="English summary",
                        locale="en",
                        kind="ENGINEERING",
                        kind_name="工程",
                        seconds="$n1766900000",
                    ),
                    _blog_obj(
                        uid="en-fallback-post",
                        title="English Article Without Chinese Translation",
                        desc="$$100M benchmark details",
                        locale="en",
                        kind="ENGINEERING",
                        kind_name="工程",
                        seconds="$n1766800000",
                    ),
                ],
            },
            {
                "$typeName": "operation.v1.HomePageBlogGroup",
                "kind": "COMPANY",
                "kindName": "公司",
                "blogs": [
                    _blog_obj(
                        uid="both-zh-and-en",
                        title="中文工程文章",
                        desc="$9a",
                        locale="zh-CN",
                        kind="COMPANY",
                        kind_name="公司",
                        seconds="$n1766900000",
                    ),
                    _blog_obj(
                        uid="empty-desc-post",
                        title="无摘要公告",
                        desc="",
                        locale="zh-CN",
                        kind="COMPANY",
                        kind_name="公司",
                        seconds=1766700000,
                    ),
                ],
            },
        ],
    }
    response_json = json.dumps(response, ensure_ascii=False)
    # Split the RSC stream across two push chunks to verify multi-chunk reassembly,
    # and include a length-prefixed Flight T chunk with no trailing newline.
    flight_stream = (
        '1:"$Sreact.fragment"\n'
        f"9a:T{len(hoisted_bytes):x},{hoisted_desc}"
        f'2a:{{"initialData":{response_json}}}\n'
    )
    split_at = len(flight_stream) // 2
    return _build_next_html(
        title="博客 - Manus",
        description="访问 Manus 博客，了解更多关于我们未来发展的思考。",
        flight_chunks=[flight_stream[:split_at], flight_stream[split_at:]],
        extra_pushes=["[0]"],
    )


class TestManusSource(unittest.TestCase):
    def test_parse_blog_index_decodes_flight_chunks_dedups_and_prefers_chinese(
        self,
    ) -> None:
        title, description, items = parse_blog_index(_index_html(), BLOG_URL)
        self.assertEqual(title, "博客 - Manus")
        self.assertEqual(
            description, "访问 Manus 博客，了解更多关于我们未来发展的思考。"
        )
        self.assertEqual(
            [item.link for item in items],
            [
                f"{BLOG_URL}/both-zh-and-en",
                f"{BLOG_URL}/en-fallback-post",
                f"{BLOG_URL}/empty-desc-post",
            ],
        )

        # Duplicate recordUid upgrades to Chinese version, decodes T chunk, merges categories.
        shared = items[0]
        self.assertEqual(shared.title, "中文工程文章")
        self.assertEqual(
            shared.summary,
            "这是被 React Flight 提升到独立 T 块中的长摘要，包含多字节中文字符。",
        )
        self.assertEqual(shared.categories, ("工程", "公司"))
        self.assertEqual(
            shared.pub_date,
            datetime.fromtimestamp(1766900000, tz=SHANGHAI_TZ),
        )

        # English fallback entry preserves its text, unescapes $$, and keeps Chinese category.
        en_fallback = items[1]
        self.assertEqual(en_fallback.title, "English Article Without Chinese Translation")
        self.assertEqual(en_fallback.summary, "$100M benchmark details")
        self.assertEqual(en_fallback.categories, ("工程",))

        # Empty desc stays empty so RSS omits duplicate title in <description>.
        self.assertEqual(items[2].summary, "")

    def test_parse_blog_index_missing_or_empty_payload_raises(self) -> None:
        with self.assertRaises(ValueError):
            parse_blog_index("<html><head><title>Empty</title></head><body></body></html>")

        empty_groups_html = _build_next_html(
            title="博客 - Manus",
            description="desc",
            flight_chunks=[
                '1:{"$typeName":"operation.v1.ListHomePageBlogV2Response","groups":[]}\n'
            ],
        )
        with self.assertRaises(ValueError):
            parse_blog_index(empty_groups_html)

    def test_build_feed_builds_zh_cn_feed_from_single_page(self) -> None:
        pages = {BLOG_URL: _index_html()}
        feed = build_feed(fetcher=lambda url: pages[url])

        self.assertEqual(feed.id, "manus")
        self.assertEqual(feed.title, "博客 - Manus")
        self.assertEqual(feed.link, BLOG_URL)
        self.assertEqual(feed.language, "zh-CN")
        self.assertEqual(len(feed.items), 3)


if __name__ == "__main__":
    unittest.main()
