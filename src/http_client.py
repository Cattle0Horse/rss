import time
import urllib.error
import urllib.request

DEFAULT_HEADERS = {
    "User-Agent": "Mozilla/5.0 (compatible; personal-rss-bot/1.0)",
    "Accept": "text/html,application/xhtml+xml;q=0.9,*/*;q=0.8",
}


def fetch_text(url: str, timeout: int = 20, retries: int = 3) -> str:
    last_error: Exception | None = None
    for attempt in range(retries):
        req = urllib.request.Request(url, headers=DEFAULT_HEADERS)
        try:
            with urllib.request.urlopen(req, timeout=timeout) as resp:
                charset = resp.headers.get_content_charset() or "utf-8"
                return resp.read().decode(charset, errors="replace")
        except urllib.error.HTTPError as exc:
            if 400 <= exc.code < 500:
                raise
            last_error = exc
        except urllib.error.URLError as exc:
            last_error = exc

        if attempt < retries - 1:
            time.sleep(2**attempt)

    assert last_error is not None
    raise last_error
