from abc import ABC, abstractmethod
from typing import Any

from app.core.enums import SourceType


class DiscoverySource(ABC):
    """Базовый абстрактный класс для всех источников"""

    @abstractmethod
    async def fetch(self, query: str | None = None, limit: int = 100) -> list[dict]:
        """
        Fetch articles from source.
        query: поисковый запрос (для "search"-источников: SearchApi, Tavily,
               Serper, MediaCloud). Источники-фиды (RSS, TheNewsAPI, Currents,
               Miniflux) параметр игнорируют и просто отдают последние записи.
        """
        pass

    @property
    @abstractmethod
    def source_type(self) -> SourceType:
        pass


class DiscoveredArticleDict(dict[str, Any]):
    """Тип для единообразия статей"""

    pass
