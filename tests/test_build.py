import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest.mock import patch

from src import build
from src.models import Feed, FeedItem


class TestBuildRemoteDiff(unittest.TestCase):
    def _create_dist(self, root: Path) -> list[Path]:
        xml_path = root / "demo.xml"
        html_path = root / "index.html"
        xml_path.write_text("<rss>same</rss>", encoding="utf-8")
        html_path.write_text("<html>same</html>", encoding="utf-8")
        return [xml_path, html_path]

    def test_is_remote_identical_true_when_all_match(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            out_dir = Path(tmp)
            files = self._create_dist(out_dir)
            remote = {
                "https://example.github.io/rss/demo.xml": "<rss>same</rss>",
                "https://example.github.io/rss/index.html": "<html>same</html>",
            }
            self.assertTrue(
                build.is_remote_identical(
                    out_dir,
                    files,
                    "https://example.github.io/rss",
                    fetcher=lambda url: remote[url],
                )
            )

    def test_is_remote_identical_false_when_single_file_differs(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            out_dir = Path(tmp)
            files = self._create_dist(out_dir)
            remote = {
                "https://example.github.io/rss/demo.xml": "<rss>old</rss>",
                "https://example.github.io/rss/index.html": "<html>same</html>",
            }
            self.assertFalse(
                build.is_remote_identical(
                    out_dir,
                    files,
                    "https://example.github.io/rss",
                    fetcher=lambda url: remote[url],
                )
            )

    def test_is_remote_identical_false_on_remote_error(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            out_dir = Path(tmp)
            files = self._create_dist(out_dir)

            def missing(_url: str) -> str:
                raise FileNotFoundError("404")

            self.assertFalse(
                build.is_remote_identical(
                    out_dir,
                    files,
                    "https://example.github.io/rss",
                    fetcher=missing,
                )
            )

    def test_main_writes_github_output_changed_flag(self) -> None:
        fake_feed = Feed(
            id="demo",
            title="Demo",
            link="https://example.com",
            description="Desc",
            items=[
                FeedItem(
                    title="Post",
                    link="https://example.com/1",
                    guid="https://example.com/1",
                    pub_date=datetime(2026, 1, 1, tzinfo=timezone(timedelta(hours=8))),
                    summary="Summary",
                    content_html="<p>Body</p>",
                )
            ],
        )

        with tempfile.TemporaryDirectory() as tmp:
            out_dir = Path(tmp) / "dist"
            gh_output = Path(tmp) / "gh_output.txt"

            with (
                patch.dict(build.SOURCES, {"demo": lambda: fake_feed}, clear=True),
                patch.object(build, "is_remote_identical", return_value=True),
            ):
                code = build.main(
                    [
                        "--out-dir",
                        str(out_dir),
                        "--base-url",
                        "https://example.github.io/rss",
                        "--check-remote",
                        "--github-output",
                        str(gh_output),
                    ]
                )
            self.assertEqual(code, 0)
            self.assertEqual(gh_output.read_text(encoding="utf-8"), "changed=false\n")

            gh_output.write_text("", encoding="utf-8")
            with (
                patch.dict(build.SOURCES, {"demo": lambda: fake_feed}, clear=True),
                patch.object(build, "is_remote_identical", return_value=False),
            ):
                code = build.main(
                    [
                        "--out-dir",
                        str(out_dir),
                        "--base-url",
                        "https://example.github.io/rss",
                        "--check-remote",
                        "--github-output",
                        str(gh_output),
                    ]
                )
            self.assertEqual(code, 0)
            self.assertEqual(gh_output.read_text(encoding="utf-8"), "changed=true\n")


if __name__ == "__main__":
    unittest.main()
