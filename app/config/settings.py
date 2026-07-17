from functools import lru_cache

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict
from sqlalchemy.engine import URL


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
        case_sensitive=True,
    )

    POSTGRES_HOST: str = "localhost"
    POSTGRES_PORT: int = 5432
    POSTGRES_USER: str = "ai_news"
    POSTGRES_PASSWORD: str = "postgres"
    POSTGRES_DB: str = "ai_news"

    REDIS_HOST: str = "localhost"
    REDIS_PORT: int = 6379
    REDIS_DB: int = 0
    REDIS_PASSWORD: str | None = None

    QDRANT_HOST: str = "localhost"
    QDRANT_PORT: int = 6333
    QDRANT_API_KEY: str | None = None
    QDRANT_COLLECTION: str = "news_articles"

    EMBEDDING_MODEL: str = "BAAI/bge-m3"
    EMBEDDING_DIMENSION: int = 1024

    TAVILY_API_KEY: str | None = None
    SERPER_API_KEY: str | None = None
    THENEWSAPI_KEY: str | None = None
    SEARCHAPI_API_KEY: str | None = None
    MINIFLUX_BASE_URL: str | None = None
    MINIFLUX_API_KEY: str | None = None
    CURRENTS_API_KEY: str | None = None
    MEDIACLOUD_API_KEY: str | None = None
    MEDIACLOUD_COLLECTION_IDS: str | None = None

    APP_ENV: str = "development"
    DEBUG: bool = True
    API_KEY: str | None = None
    CORS_ORIGINS: str = "http://localhost:3000,http://localhost:8501"
    LOG_FILE: str | None = None

    OPENCODE_MODEL: str = "opencode/big-pickle"
    OPENCODE_TIMEOUT_SECONDS: int = Field(default=180, ge=10, le=900)
    OPENCODE_MAX_ATTEMPTS: int = Field(default=2, ge=1, le=3)
    
    ENABLE_SCHEDULER: bool = True
    DISCOVERY_SCHEDULE_HOURS: int = 6


    JWT_SECRET_KEY: str = "insecure-dev-secret-change-me-in-env"
    JWT_ALGORITHM: str = "HS256"
    ACCESS_TOKEN_EXPIRE_MINUTES: int = Field(default=30, ge=1, le=1440)
    REFRESH_TOKEN_EXPIRE_DAYS: int = Field(default=30, ge=1, le=365)
    REFRESH_COOKIE_NAME: str = "refresh_token"

    
    STORY_MATCH_ENABLED: bool = True
    STORY_MATCH_SIMILARITY_THRESHOLD: float = Field(default=0.72, ge=0.0, le=1.0)
    STORY_MATCH_LOOKBACK_DAYS: int = Field(default=14, ge=1, le=365)

    @property
    def DATABASE_URL(self) -> str:
        return URL.create(
            drivername="postgresql+psycopg2",
            username=self.POSTGRES_USER,
            password=self.POSTGRES_PASSWORD,
            host=self.POSTGRES_HOST,
            port=self.POSTGRES_PORT,
            database=self.POSTGRES_DB,
        ).render_as_string(hide_password=False)

    @property
    def cors_origin_list(self) -> list[str]:
        return [origin.strip() for origin in self.CORS_ORIGINS.split(",") if origin.strip()]

    @property
    def mediacloud_collection_id_list(self) -> list[int]:
        if not self.MEDIACLOUD_COLLECTION_IDS:
            return []
        return [int(x.strip()) for x in self.MEDIACLOUD_COLLECTION_IDS.split(",") if x.strip()]


@lru_cache
def get_settings() -> Settings:
    return Settings()


settings = get_settings()