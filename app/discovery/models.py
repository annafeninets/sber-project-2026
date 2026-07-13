from dataclasses import dataclass
from datetime import datetime


@dataclass
class ArticleCandidate:
    title: str
    url: str
    source: str | None
    published_at: datetime | None
    language: str | None
