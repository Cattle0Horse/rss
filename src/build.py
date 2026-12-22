import argparse
import os
import sys
from collections.abc import Callable
from pathlib import Path

from src.http_client import fetch_text
from src.models import Feed
from src.rss import render_index_html, render_rss
from src.sources import SOURCES


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Build standalone RSS feeds.")
    parser.add_argument(
        "--out-dir",
        default="dist",
        help="Output directory for generated XML files and index.html (default: dist)",
    )
    parser.add_argument(
        "--source",
        action="append",
        dest="sources",
        help="Specific source ID to build (repeatable). Defaults to all sources.",
    )
    parser.add_argument(
        "--base-url",
        default=os.environ.get("RSS_BASE_URL") or None,
        help="Public base URL for Pages (e.g. https://user.github.io/rss).",
    )
    parser.add_argument(
        "--check-remote",
        action="store_true",
        help="Compare generated files against the published Pages URL.",
    )
    parser.add_argument(
        "--github-output",
        default=None,
        help="Optional path to GitHub Actions output file for changed=true|false.",
    )
    return parser.parse_args(argv)


def is_remote_identical(
    out_dir: Path,
    generated_files: list[Path],
    base_url: str,
    fetcher: Callable[[str], str] = fetch_text,
) -> bool:
    base = base_url.rstrip("/")
    for local_path in generated_files:
        rel_path = local_path.relative_to(out_dir).as_posix()
        remote_url = f"{base}/{rel_path}"
        local_text = local_path.read_text(encoding="utf-8")
        try:
            remote_text = fetcher(remote_url)
        except Exception as exc:
            print(f"[diff] remote unavailable for {remote_url}: {exc}")
            return False
        if remote_text != local_text:
            print(f"[diff] changed: {rel_path}")
            return False
    return True


def _write_github_output(output_path: str | None, changed: bool) -> None:
    if not output_path:
        return
    with Path(output_path).open("a", encoding="utf-8") as fh:
        fh.write(f"changed={'true' if changed else 'false'}\n")


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)
    out_dir = Path(args.out_dir)
    base_url = args.base_url.rstrip("/") if args.base_url else None

    target_ids = args.sources if args.sources else list(SOURCES.keys())
    unknown = [sid for sid in target_ids if sid not in SOURCES]
    if unknown:
        print(
            f"[error] Unknown source(s): {', '.join(unknown)}. "
            f"Available: {', '.join(SOURCES.keys())}",
            file=sys.stderr,
        )
        return 1

    out_dir.mkdir(parents=True, exist_ok=True)
    built_feeds: list[Feed] = []
    generated_files: list[Path] = []
    failed = False

    for source_id in target_ids:
        try:
            feed = SOURCES[source_id]()
        except Exception as exc:
            print(f"[error] [{source_id}] build failed: {exc}", file=sys.stderr)
            failed = True
            continue

        self_url = f"{base_url}/{feed.id}.xml" if base_url else None
        xml_content = render_rss(feed, self_url=self_url)
        output_path = out_dir / f"{feed.id}.xml"
        output_path.write_text(xml_content, encoding="utf-8")
        generated_files.append(output_path)

        latest = (
            max(item.pub_date for item in feed.items).strftime("%Y-%m-%d")
            if feed.items
            else "—"
        )
        print(f"[ok] {output_path} ({len(feed.items)} items, latest {latest})")
        built_feeds.append(feed)

    if failed:
        return 1

    index_path = out_dir / "index.html"
    index_path.write_text(
        render_index_html(built_feeds, base_url=base_url), encoding="utf-8"
    )
    generated_files.append(index_path)
    print(f"[ok] {index_path} ({len(built_feeds)} feeds)")

    changed = True
    if args.check_remote and base_url:
        changed = not is_remote_identical(out_dir, generated_files, base_url)
        print(f"[diff] changed={'true' if changed else 'false'}")

    _write_github_output(args.github_output, changed)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
