import requests
from typing import List, Dict, Optional
from app.config.settings import settings
from app.config.logging import logger


class CurrentsAPIService:
    """
    Источник новостей CurrentsAPI (https://currentsapi.services).
    Используется стабильный /v1/latest-news эндпоинт.
    """

    def __init__(self):
        self.api_key = settings.CURRENTS_API_KEY
        self.language = "ru"

    async def fetch(self, query: Optional[str] = None, limit: int = 30) -> List[Dict]:
        # query игнорируется: /v1/latest-news отдаёт общий фид, а не поиск
        if not self.api_key:
            return []
        try:
            response = requests.get(
                "https://api.currentsapi.services/v1/latest-news",
                params={
                    "apiKey": self.api_key,
                    "language": self.language,
                    "page_size": min(limit, 20),
                },
                timeout=15,
            )
            if response.status_code == 200:
                data = response.json()
                articles = []
                for item in data.get("news", [])[:limit]:
                    articles.append({
                        "title": item.get("title"),
                        "url": item.get("url"),
                        "text": item.get("description", ""),
                        "source": "CurrentsAPI",
                        "published_date": item.get("published"),
                    })
                logger.info(f"CurrentsAPI returned {len(articles)} articles")
                return articles
            else:
                logger.warning(f"CurrentsAPI error: {response.status_code} {response.text[:200]}")
                return []
        except Exception as e:
            logger.error(f"CurrentsAPI exception: {e}")
            return []


currents = CurrentsAPIService()