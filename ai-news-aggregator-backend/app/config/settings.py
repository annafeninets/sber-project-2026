from pydantic_settings import BaseSettings, SettingsConfigDict
from typing import Optional,List


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    POSTGRES_HOST: str = "localhost"
    POSTGRES_PORT: int = 5432
    POSTGRES_USER: str = "postgres"
    POSTGRES_PASSWORD: str = "postgres"
    POSTGRES_DB: str = "ai_news"                    

    REDIS_HOST: str = "localhost"
    REDIS_PORT: int = 6379
    REDIS_DB: int = 0
    REDIS_PASSWORD: Optional[str] = None

    QDRANT_HOST: str = "localhost"
    QDRANT_PORT: int = 6333
    QDRANT_API_KEY: Optional[str] = None

    TAVILY_API_KEY: Optional[str] = None
    SERPER_API_KEY: Optional[str]=None
    THENEWSAPI_KEY: Optional[str] = None
    SEARCHAPI_API_KEY: Optional[str] = None  
    MINIFLUX_BASE_URL: Optional[str] = None       
    MINIFLUX_API_KEY: Optional[str] = None
    CURRENTS_API_KEY: Optional[str]= None 
    MEDIACLOUD_API_KEY: Optional[str]=None
    MEDIACLOUD_COLLECTION_IDS: Optional[str] = None

    APP_ENV: str = "development"
    DEBUG: bool = True

    @property
    def DATABASE_URL(self) -> str:
        return f"postgresql+psycopg2://{self.POSTGRES_USER}:{self.POSTGRES_PASSWORD}@{self.POSTGRES_HOST}:{self.POSTGRES_PORT}/{self.POSTGRES_DB}"
    @property
    def mediacloud_collection_id_list(self) -> List[int]:
        if not self.MEDIACLOUD_COLLECTION_IDS:
            return []
        return [int(x.strip()) for x in self.MEDIACLOUD_COLLECTION_IDS.split(",") if x.strip()]


settings = Settings()