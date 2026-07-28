from functools import lru_cache

from pydantic import Field, SecretStr, model_validator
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
    POSTGRES_USER: str = "postgres"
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
    BRAVE_API_KEY: str | None = None
    YOU_API_KEY: str | None = None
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
    JWT_SECRET: str = "development-only-change-me-at-least-32-bytes"
    # AI-5 uses this name. Keep both names during the transition so old
    # deployments and the new auth module sign tokens with the same secret.
    JWT_SECRET_KEY: str = "development-only-change-me-at-least-32-bytes"
    JWT_ALGORITHM: str = "HS256"
    JWT_ISSUER: str = "ai-news-aggregator"
    ACCESS_TOKEN_EXPIRE_MINUTES: int = Field(default=20, ge=5, le=1440)
    REFRESH_TOKEN_EXPIRE_DAYS: int = Field(default=30, ge=1, le=365)
    COOKIE_SECURE: bool = False
    COOKIE_DOMAIN: str | None = None
    REFRESH_COOKIE_NAME: str = "refresh"
    CORS_ORIGINS: str = "http://localhost:3000,http://localhost:8501"
    LOG_FILE: str | None = None

    OPENCODE_MODEL: str = "opencode/big-pickle"
    OPENCODE_API_KEY: SecretStr | None = None
    OPENCODE_TIMEOUT_SECONDS: int = Field(default=180, ge=10, le=900)
    OPENCODE_MAX_ATTEMPTS: int = Field(default=2, ge=1, le=3)
    CELERY_BROKER_URL: str | None = None
    CELERY_RESULT_BACKEND: str | None = None
    TOPIC_JOB_LOCK_SECONDS: int = Field(default=1800, ge=60, le=86400)
    ENABLE_SCHEDULER: bool = False
    DISCOVERY_SCHEDULE_HOURS: int = Field(default=6, ge=1, le=168)
    STORY_MATCH_ENABLED: bool = True
    STORY_MATCH_SIMILARITY_THRESHOLD: float = Field(default=0.72, ge=0.0, le=1.0)
    STORY_MATCH_LOOKBACK_DAYS: int = Field(default=14, ge=1, le=365)

    # DBSCAN в StoryBuilder кластеризует статьи одного прогона discovery чисто
    # по похожести эмбеддингов, без учёта времени публикации — из-за этого
    # два разных, разнесённых по времени события с похожей формулировкой
    # ("OpenAI анонсировала GPT-4" / "...GPT-5") рисковали слипнуться в одну
    # историю. Этот порог не даёт объединить статьи, между датами публикации
    # которых больше STORY_CLUSTER_MAX_TIME_GAP_HOURS, независимо от того,
    # насколько похожи их эмбеддинги.
    STORY_CLUSTER_MAX_TIME_GAP_HOURS: int = Field(default=72, ge=1, le=24 * 30)

    # Скачивание+извлечение текста статей теперь ограничено семафором
    INGESTION_DOWNLOAD_CONCURRENCY: int = Field(default=10, ge=1, le=50)
    # Статьи короче этого отбрасываются
    # целиком, а не публикуются с почти пустым текстом
    MIN_ARTICLE_TEXT_LENGTH: int = Field(default=150, ge=0, le=2000)
    # Домены, которые не должны попадать дальше конвейера, даже если их вернул
    # один из discovery-источников.
    SOURCE_DOMAIN_DENYLIST: str = ""
    # Обратное denylist'у: домены, которым доверяем независимо от того, какой
    # discovery-источник их вернул (в т.ч. общие веб-поисковики). Не отменяет
    # понижение веса generic-поиска само по себе.
    SOURCE_DOMAIN_ALLOWLIST: str = ""
    # SearchApi/Tavily/Serper/Brave — общие веб-поисковики: находят что угодно
    # похожее на запрос по ключевым словам, включая тематически далёкие
    # статьи. Фильтруются по косинусной близости эмбеддинга query к
    # эмбеддингу title+description статьи, до скачивания/извлечения полного
    # текста.
    RELEVANCE_FILTER_ENABLED: bool = True
    RELEVANCE_MIN_SIMILARITY: float = Field(default=0.28, ge=0.0, le=1.0)

    # Кликбейт/спам-эвристики по заголовку — дешёвая regex-проверка на этапе
    # discovery, до скачивания. В отличие от relevance-фильтра выше,
    # применяется ко всем источникам.
    CLICKBAIT_TITLE_FILTER_ENABLED: bool = True
    # Шаблонный спам одного домена в одном прогоне — паттерн вроде
    # marketbeat.com: "X to release earnings on Tuesday" под разные компании
    # разом.обнаружение: домен приносит в этом прогоне много статей с почти одинаковой структурой заголовка.
    TEMPLATE_SPAM_FILTER_ENABLED: bool = True
    TEMPLATE_SPAM_MIN_ARTICLES: int = Field(default=4, ge=2, le=50)
    TEMPLATE_SPAM_MIN_SIMILARITY: float = Field(default=0.55, ge=0.0, le=1.0)

    # Обогащение статьи ключевыми словами и сущностями (zero-shot рубрика
    # снята — см. app.processing.story_topics, дублировала его на уровне
    # статьи вместо истории, и была write-only).
    ARTICLE_ENRICHMENT_ENABLED: bool = True
    KEYWORDS_PER_ARTICLE: int = Field(default=8, ge=1, le=30)
    ENTITIES_PER_ARTICLE: int = Field(default=10, ge=1, le=30)
    SPACY_MODEL_NAME: str = "ru_core_news_sm"
    # Размер внутреннего чанка для nlp.pipe() в extract_entities_batch —
    # не влияет на корректность, только на то, сколько текстов spaCy
    # обрабатывает за один внутренний проход.
    SPACY_PIPE_BATCH_SIZE: int = Field(default=32, ge=1, le=256)

    # Мульти-лейбл разметка Story фиксированным справочником canonical_topics
    # (20 системных тем) — для карточки AI Feed и персонального фильтра
    # ленты.
    STORY_TOPIC_TAGGING_ENABLED: bool = True
    STORY_TOPIC_MIN_SIMILARITY: float = Field(default=0.22, ge=0.0, le=1.0)
    STORY_TOPIC_MAX_LABELS: int = Field(default=3, ge=1, le=20)

    # Interest Score — простая взвешенная сумма по
    # сигналам вовлечённости из UserAction. Веса —
    # (+5 like, +3 bookmark, +2 дочитал, -2 сразу закрыл, -5 dislike);
    # затухание по времени — множитель поверх этой суммы, см.
    # INTEREST_SCORE_DECAY_* ниже и app.personalization.compute_interest_score.
    INTEREST_SCORE_LIKE: int = 5
    INTEREST_SCORE_DISLIKE: int = -5
    INTEREST_SCORE_BOOKMARK: int = 3
    INTEREST_SCORE_COMPLETED_READ: int = 2
    INTEREST_SCORE_QUICK_CLOSE: int = -2
    # "Дочитал" = достиг этой глубины скролла (0..1) хотя бы за один заход.
    INTEREST_SCORE_COMPLETION_SCROLL_DEPTH: float = Field(default=0.85, ge=0.0, le=1.0)
    # "Сразу закрыл" = открыл, но не задержался дольше этого времени и не
    # проскроллил дальше самого начала — сигнал именно быстрого ухода, а не
    # просто короткой статьи, которую честно дочитали за пару секунд.
    INTEREST_SCORE_QUICK_CLOSE_SECONDS: int = 3
    INTEREST_SCORE_QUICK_CLOSE_SCROLL_DEPTH: float = Field(default=0.15, ge=0.0, le=1.0)
    # Затухание по времени — множитель поверх уже сохранённых сырых
    # сигналов (см. docstring compute_interest_score), UserAction не
    # переписывается. Экспоненциальное, та же формула, что и
    # compute_freshness: 1.0 сразу после последнего действия, вдвое каждые
    # INTEREST_SCORE_DECAY_HALF_LIFE_HOURS часов с момента UserAction.updated_at.
    # Полгода вовлечённости в тему полгода назад не должно значить столько
    # же, сколько то же самое на прошлой неделе.
    INTEREST_SCORE_DECAY_ENABLED: bool = True
    INTEREST_SCORE_DECAY_HALF_LIFE_HOURS: float = Field(default=168.0, gt=0.0)  # 7 дней

    # Персистентная статистика качества источников/доменов копится сама на каждом обычном
    # ingestion-прогоне, а не только через ручной tests/test_source_quality.py.
    SOURCE_QUALITY_TRACKING_ENABLED: bool = True
    # Автоматическая проверка накопленной статистики: если extraction_success_rate
    # источника/домена за последние SOURCE_QUALITY_LOOKBACK_DAYS дней ниже
    # SOURCE_QUALITY_MIN_SUCCESS_RATE — WARNING в лог.
    SOURCE_QUALITY_CHECK_ENABLED: bool = True
    SOURCE_QUALITY_LOOKBACK_DAYS: int = Field(default=14, ge=1, le=365)
    # Меньше этого числа сэмплов — доверять проценту рано (2 статьи из 2
    # неудачных не значат "источник плохой", а мало данных).
    SOURCE_QUALITY_MIN_SAMPLES: int = Field(default=20, ge=1, le=10_000)
    SOURCE_QUALITY_MIN_SUCCESS_RATE: float = Field(default=0.3, ge=0.0, le=1.0)
    # Проверка — дешёвый агрегирующий SQL-запрос, но без троттлинга каждый
    # обычный прогон discovery заново логировал бы то же самое об одних и тех
    # же давно известных проблемных источниках.
    SOURCE_QUALITY_CHECK_COOLDOWN_HOURS: int = Field(default=24, ge=1, le=168)
    # Автоматическое, временное применение
    # результата проверки: домены/source_type ниже SOURCE_QUALITY_MIN_SUCCESS_RATE
    # реально исключаются/понижаются в весе, а не только логируются WARNING'ом.
    # Выключено по умолчанию.
    SOURCE_QUALITY_AUTO_ACTION_ENABLED: bool = False
    # Хранится в Redis с этим TTL. Каждый повторный запуск _check_source_quality,
    # подтвердивший проблему, обновляет TTL заново (полная перезапись набора,
    # не накопление) — поэтому действие держится ровно пока проблема
    # продолжает подтверждаться на очередной проверке, и само истекает
    # максимум через это время после последнего подтверждения, если качество
    # незаметно восстановилось, а перепроверка почему-то не запускалась.
    SOURCE_QUALITY_AUTO_ACTION_TTL_HOURS: int = Field(default=72, ge=1, le=24 * 30)
    # TTL записи статуса фоновой задачи POST /discovery/search в Redis
    DISCOVERY_SEARCH_TASK_TTL_SECONDS: int = Field(default=3600, ge=60, le=86400)

    # Trigger Engine — "Следить за: OpenAI/NVIDIA/Ukraine". UserTrigger
    # привязан к Topic (не к CanonicalTopic): пользователь подписывается на
    # конкретный поисковый топик (свой custom или системный), и получает
    # Notification при каждом новом батче статей у Story с этим topic_id —
    # без дополнительного NLP-сопоставления по ключевым словам.
    TRIGGER_ENGINE_ENABLED: bool = True

    # Digest Generator — берёт уже готовые Story/summary без какой-либо
    # дополнительной LLM-обработки, просто агрегирует лучшие по
    # (importance_score, publishedAt) за окно времени, опционально
    # отфильтрованные по slug из canonical_topics.
    DIGEST_GENERATION_ENABLED: bool = True
    DIGEST_STORY_LIMIT: int = Field(default=10, ge=1, le=50)
    DIGEST_MORNING_LOOKBACK_HOURS: int = Field(default=12, ge=1, le=72)
    DIGEST_EVENING_LOOKBACK_HOURS: int = Field(default=12, ge=1, le=72)
    DIGEST_DAILY_TOPIC_LOOKBACK_HOURS: int = Field(default=24, ge=1, le=72)
    DIGEST_WEEKLY_TOPIC_LOOKBACK_HOURS: int = Field(default=168, ge=24, le=24 * 30)
    # Локальные часы (0-23, время сервера) для утреннего/вечернего дайджеста
    # в шедулере.
    DIGEST_MORNING_HOUR: int = Field(default=8, ge=0, le=23)
    DIGEST_EVENING_HOUR: int = Field(default=20, ge=0, le=23)

    # Итоговая формула персонализации ленты — веса четырёх независимых
    # сигналов (см. app.personalization.compute_personalized_score). Сумма
    # весов не обязана равняться 1 — это просто относительная важность
    # компонент, не проценты.
    PERSONALIZATION_WEIGHT_EXPLICIT: float = Field(default=1.0, ge=0.0)
    PERSONALIZATION_WEIGHT_INTEREST: float = Field(default=1.0, ge=0.0)
    PERSONALIZATION_WEIGHT_FRESHNESS: float = Field(default=1.0, ge=0.0)
    PERSONALIZATION_WEIGHT_RELEVANCE: float = Field(default=0.5, ge=0.0)
    # explicit — не бинарный сигнал, а один из двух уровней (см.
    # app.personalization.compute_personalized_score): UserTrigger даёт
    # полный вес 1.0, простая подписка на топик без триггера — этот,
    # более слабый вес (< 1.0).
    PERSONALIZATION_EXPLICIT_SUBSCRIBED_SCORE: float = Field(default=0.6, ge=0.0, le=1.0)
    # Экспоненциальное затухание свежести: через столько часов после
    # publishedAt сигнал свежести падает вдвое.
    PERSONALIZATION_FRESHNESS_HALF_LIFE_HOURS: float = Field(default=18.0, gt=0.0)

    @model_validator(mode="after")
    def validate_production_secrets(self):
        default_jwt_secret = "development-only-change-me-at-least-32-bytes"
        if self.JWT_SECRET == default_jwt_secret and self.JWT_SECRET_KEY != default_jwt_secret:
            self.JWT_SECRET = self.JWT_SECRET_KEY
        elif self.JWT_SECRET_KEY == default_jwt_secret:
            self.JWT_SECRET_KEY = self.JWT_SECRET
        if self.APP_ENV == "production":
            if (
                self.JWT_SECRET == "development-only-change-me-at-least-32-bytes"
                or self.JWT_SECRET.startswith("replace-with")
                or len(self.JWT_SECRET) < 32
            ):
                raise ValueError("JWT_SECRET must contain at least 32 random characters in production")
            if not self.API_KEY or self.API_KEY.startswith("replace-with") or len(self.API_KEY) < 24:
                raise ValueError("API_KEY must contain at least 24 random characters in production")
            if not self.COOKIE_SECURE:
                raise ValueError("COOKIE_SECURE must be true in production")
        return self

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

    @property
    def source_domain_denylist_set(self) -> set[str]:
        return {
            domain.strip().lower().removeprefix("www.")
            for domain in self.SOURCE_DOMAIN_DENYLIST.split(",")
            if domain.strip()
        }

    @property
    def source_domain_allowlist_set(self) -> set[str]:
        return {
            domain.strip().lower().removeprefix("www.")
            for domain in self.SOURCE_DOMAIN_ALLOWLIST.split(",")
            if domain.strip()
        }

    @property
    def celery_broker_url(self) -> str:
        return self.CELERY_BROKER_URL or f"redis://{self.REDIS_HOST}:{self.REDIS_PORT}/{self.REDIS_DB}"

    @property
    def celery_result_backend(self) -> str:
        return self.CELERY_RESULT_BACKEND or f"redis://{self.REDIS_HOST}:{self.REDIS_PORT}/{self.REDIS_DB}"


@lru_cache
def get_settings() -> Settings:
    return Settings()


settings = get_settings()
