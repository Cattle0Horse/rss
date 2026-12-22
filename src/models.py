from dataclasses import dataclass, field
from datetime import datetime


@dataclass(frozen=True)
class FeedItem:
    title: str
    link: str
    guid: str
    pub_date: datetime
    summary: str
    categories: tuple[str, ...] = ()


@dataclass(frozen=True)
class Feed:
    id: str
    title: str
    link: str
    description: str
    language: str = "zh-CN"
    items: list[FeedItem] = field(default_factory=list)
