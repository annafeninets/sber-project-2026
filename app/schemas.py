from typing import Any, Optional

from pydantic import BaseModel, Field, HttpUrl, field_validator, model_validator


class Article(BaseModel):
    title: str = Field(..., min_length=1)
    url: HttpUrl
    source: Optional[str] = None
    published_at: Optional[str] = None
    language: Optional[str] = None
    description: Optional[str] = None
    text: Optional[str] = None

    @field_validator("source", mode="before")
    @classmethod
    def normalize_source(cls, value: Any) -> Optional[str]:
        if value is None:
            return None
        if isinstance(value, dict):
            return value.get("name") or value.get("id")
        return str(value)


class SummarizeNewsRequest(BaseModel):
    articles: list[Article]
    target_language: str = "ru"
    top_k: int = Field(default=10, ge=1, le=50)

    @model_validator(mode="before")
    @classmethod
    def normalize_news_api_payloads(cls, value: Any) -> Any:
        if not isinstance(value, dict):
            return value
        if "articles" in value:
            if not _is_external_articles_payload(value):
                return value

            articles = [
                article
                for article in (_normalize_article(item) for item in value.get("articles") or [])
                if article is not None
            ]
            return {
                **value,
                "articles": articles,
                "target_language": value.get("target_language", "ru"),
                "top_k": value.get("top_k", 10),
            }

        raw_articles = None
        if isinstance(value.get("data"), list):
            raw_articles = value["data"]
        elif isinstance(value.get("results"), list):
            raw_articles = value["results"]
        elif isinstance(value.get("organic_results"), list):
            raw_articles = value["organic_results"]

        if raw_articles is None:
            return value

        articles = [
            article
            for article in (_normalize_article(item) for item in raw_articles)
            if article is not None
        ]
        return {
            "articles": articles,
            "target_language": value.get("target_language", "ru"),
            "top_k": value.get("top_k", 10),
        }


def _is_external_articles_payload(value: dict[str, Any]) -> bool:
    return "status" in value or "totalResults" in value


def _normalize_article(item: Any) -> Optional[dict[str, Any]]:
    if not isinstance(item, dict):
        return None

    title = item.get("title") or item.get("name") or item.get("headline")
    url = item.get("url") or item.get("link")
    if not title or not url:
        return None

    source = item.get("source") or item.get("source_name") or item.get("displayed_link")
    published_at = item.get("published_at") or item.get("publishedAt") or item.get("date")
    description = item.get("description") or item.get("snippet")
    text = item.get("text") or item.get("content")

    return {
        "title": title,
        "url": url,
        "source": source,
        "published_at": published_at,
        "language": item.get("language"),
        "description": description,
        "text": text,
    }
