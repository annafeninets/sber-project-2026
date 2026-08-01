import requests
from typing import Optional
from app.config.settings import settings
from app.config.logging import logger

class SerperService:
    def __init__(self):
        self.api_key = settings.SERPER_API_KEY

    async def fetch(self, query: Optional[str] = None, limit: int = 20):
        if not self.api_key:
            logger.warning("Serper API key not configured")
            return []
        if not query:
            logger.info("Serper: query не задан, пропускаю (это поисковый источник)")
            return []

        try:
            payload = {
                "q": query,
                "num": limit,
                "gl": "ru",
                "hl": "ru",
                "autocorrect": True
            }

            response = requests.post(
                "https://google.serper.dev/search",
                headers={
                    'X-API-KEY': self.api_key,
                    'Content-Type': 'application/json'
                },
                json=payload,
                timeout=15
            )

            if response.status_code == 200:
                data = response.json()
                articles = []
                
                # Основные органические результаты
                for item in data.get("organic", [])[:limit]:
                    articles.append({
                        "title": item.get("title"),
                        "url": item.get("link"),
                        "text": item.get("snippet", ""),
                        "source": "Serper",
                        "published_date": None
                    })
                
                logger.info(f"Serper returned {len(articles)} results for '{query}'")
                return articles
            else:
                logger.warning(f"Serper error {response.status_code}: {response.text}")
                return []
                
        except Exception as e:
            logger.error(f"Serper exception: {e}")
            return []

serper = SerperService()