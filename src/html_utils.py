from urllib.parse import urljoin

from bs4 import BeautifulSoup, Tag

REMOVED_TAGS = ("script", "style", "button")
URL_ATTRIBUTES = ("href", "src", "poster")
SKIPPED_SCHEMES = ("#", "mailto:", "javascript:", "data:")


def _absolutize_value(value: str, base_url: str) -> str:
    stripped = value.strip()
    if not stripped or stripped.lower().startswith(SKIPPED_SCHEMES):
        return stripped
    return urljoin(base_url, stripped)


def clean_and_absolutize(
    fragment: Tag, base_url: str, *, include_root: bool = False
) -> str:
    copy_soup = BeautifulSoup(str(fragment), "html.parser")
    root = copy_soup.find()
    if not isinstance(root, Tag):
        return ""

    for tag in root.find_all(REMOVED_TAGS):
        tag.decompose()

    for tag in [root, *root.find_all(True)]:
        for attr in URL_ATTRIBUTES:
            val = tag.get(attr)
            if isinstance(val, str):
                tag[attr] = _absolutize_value(val, base_url)

    return str(root).strip() if include_root else root.decode_contents().strip()
