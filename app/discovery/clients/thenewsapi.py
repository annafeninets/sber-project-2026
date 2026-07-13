import requests
from typing import Optional
from app.config.settings import settings
from app.config.logging import logger

class TheNewsAPIService:
    def __init__(self):
        self.api_key = settings.THENEWSAPI_KEY

    async def fetch(self, query: Optional[str] = None, limit: int = 20):
        # query игнорируется: это фид последних новостей, не поисковой движок
        if not self.api_key:
            return []
        try:
            url = f"https://newsapi.org/v2/top-headlines?language=ru&apiKey={self.api_key}"
            resp = requests.get(url, timeout=10)
            if resp.status_code == 200:
                data = resp.json()
                articles = []
                for item in data.get("articles", [])[:limit]:
                    articles.append({
                        "title": item["title"],
                        "url": item["url"],
                        "text": item.get("description", ""),
                        "source": item["source"]["name"],
                        "published_date": item.get("publishedAt")
                    })
                logger.info(f"TheNewsAPI returned {len(articles)} articles")
                return articles
            return []
        except Exception as e:
            logger.error(f"TheNewsAPI error: {e}")
            return []

thenewsapi = TheNewsAPIService()