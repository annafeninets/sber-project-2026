from dataclasses import dataclass
from datetime import datetime
from typing import Optional


@dataclass(slots=True)
class ArticleCandidate:
    """
    Это только информация,
    полученная от Discovery API.
    """

    title: str

    url: str

    source: str

    published_at: Optional[datetime]

    language: str

    discovery_source: str