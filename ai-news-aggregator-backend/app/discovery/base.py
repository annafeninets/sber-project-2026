from abc import ABC, abstractmethod
from typing import List, Dict, Any, Optional
from app.core.enums import SourceType


class DiscoverySource(ABC):
    """Базовый абстрактный класс для всех источников"""

    @abstractmethod
    async def fetch(self, query: Optional[str] = None, limit: int = 100) -> List[Dict]:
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


class DiscoveredArticleDict(Dict[str, Any]):
    """Тип для единообразия статей"""
    pass