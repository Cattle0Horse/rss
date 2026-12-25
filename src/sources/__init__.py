from collections.abc import Callable

from src.models import Feed
from src.sources import antaripasaha, daihuiyi, oiloil

SOURCES: dict[str, Callable[[], Feed]] = {
    daihuiyi.SOURCE_ID: daihuiyi.build_feed,
    oiloil.SOURCE_ID: oiloil.build_feed,
    antaripasaha.SOURCE_ID: antaripasaha.build_feed,
}
