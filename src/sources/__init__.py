from collections.abc import Callable

from src.models import Feed
from src.sources import daihuiyi

SOURCES: dict[str, Callable[[], Feed]] = {
    daihuiyi.SOURCE_ID: daihuiyi.build_feed,
}
