from collections.abc import Callable

from src.models import Feed
from src.sources import daihuiyi, oiloil

SOURCES: dict[str, Callable[[], Feed]] = {
    daihuiyi.SOURCE_ID: daihuiyi.build_feed,
    oiloil.SOURCE_ID: oiloil.build_feed,
}
