from datetime import datetime

from sqlalchemy import JSON, Boolean, DateTime, FetchedValue, Float, ForeignKey, Integer, String, Text, UniqueConstraint
from sqlalchemy.dialects.postgresql import TSVECTOR
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, relationship


class Base(DeclarativeBase):
    pass


class Article(Base):
    __tablename__ = "articles"

    id: Mapped[int] = mapped_column(primary_key=True, index=True)
    url: Mapped[str] = mapped_column(String(500), unique=True, index=True)
    title: Mapped[str] = mapped_column(String(500))
    content: Mapped[str | None] = mapped_column(Text, nullable=True)
    summary: Mapped[str | None] = mapped_column(Text, nullable=True)
    language: Mapped[str | None] = mapped_column(String(10), nullable=True)
    original_language: Mapped[str | None] = mapped_column(String(10), nullable=True)
    authors: Mapped[list | None] = mapped_column(JSON, nullable=True)
    published_date: Mapped[datetime | None] = mapped_column(DateTime, nullable=True, index=True)
    source: Mapped[str | None] = mapped_column(String(200), nullable=True)
    source_type: Mapped[str | None] = mapped_column(String(20), nullable=True)
    hash: Mapped[str | None] = mapped_column(String(64), unique=True, index=True)
    embedding_id: Mapped[str | None] = mapped_column(String(100), nullable=True)
    importance_score: Mapped[float] = mapped_column(Float, default=0.0, index=True)
    summary_generated_by: Mapped[str] = mapped_column(String(20), default="extractive")
    keywords: Mapped[list[str] | None] = mapped_column(JSON, nullable=True)
    entities: Mapped[list[dict] | None] = mapped_column(JSON, nullable=True)
    # STORED generated column (см. миграцию f443037dab41) — Postgres сам
    # пересчитывает её на каждый INSERT/UPDATE title/summary/content, в
    # Python эта колонка никогда не устанавливается явно (иначе Postgres
    # отверг бы INSERT/UPDATE с явным значением для generated-колонки).
    # TSVECTOR — только Postgres; на SQLite (юнит-тесты с in-memory БД) та же
    # колонка рендерится как обычный TEXT — там нет полнотекстового индекса,
    # но и не нужен: тесты не проверяют сам поиск, а с in-memory create_all
    # запросы FTS туда не идут вовсе.
    search_vector: Mapped[str | None] = mapped_column(
        TSVECTOR().with_variant(Text(), "sqlite"),
        nullable=True,
        deferred=True,
        server_default=FetchedValue(),
        server_onupdate=FetchedValue(),
    )

    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)

    topics: Mapped[list["Topic"]] = relationship("Topic", secondary="topic_articles", back_populates="articles")


class Story(Base):
    __tablename__ = "stories"

    id: Mapped[int] = mapped_column(primary_key=True, index=True)
    title: Mapped[str] = mapped_column(String(500))
    summary: Mapped[str | None] = mapped_column(Text, nullable=True)
    topic: Mapped[str | None] = mapped_column(String(100), nullable=True)
    topic_id: Mapped[int | None] = mapped_column(
        ForeignKey("topics.id", ondelete="SET NULL"), nullable=True, index=True
    )
    cluster_id: Mapped[str] = mapped_column(String(50), unique=True, index=True)
    centroid: Mapped[list[float] | None] = mapped_column(JSON, nullable=True)
    # AI-5 keeps a normalized centroid and an explicit size for matching the
    # same event across separate discovery runs. ``centroid`` remains for
    # compatibility with the existing feed and migration history.
    centroid_embedding: Mapped[list[float] | None] = mapped_column(JSON, nullable=True)
    article_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    articles: Mapped[list["Article"]] = relationship("Article", secondary="story_articles")
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)

    updates: Mapped[list["StoryUpdate"]] = relationship(
        "StoryUpdate", back_populates="story", cascade="all, delete-orphan", order_by="StoryUpdate.id"
    )
    canonical_topics: Mapped[list["CanonicalTopic"]] = relationship("CanonicalTopic", secondary="story_topics")


class StoryArticle(Base):
    __tablename__ = "story_articles"
    story_id: Mapped[int] = mapped_column(ForeignKey("stories.id", ondelete="CASCADE"), primary_key=True)
    article_id: Mapped[int] = mapped_column(ForeignKey("articles.id", ondelete="CASCADE"), primary_key=True)


class StoryUpdate(Base):
    """
    Один "батч" сюжета: статьи, привязанные к Story за один конкретный прогон
    discovery, плюс саммари, составленное исключительно из них. Событие (Story) — постоянно; обновления —
    то, что пользователь реально читает и что может быть "прочитано" отдельно
    от самого события, которое остаётся жить дальше.
    """

    __tablename__ = "story_updates"

    id: Mapped[int] = mapped_column(primary_key=True, index=True)
    story_id: Mapped[int] = mapped_column(ForeignKey("stories.id", ondelete="CASCADE"), index=True)
    summary: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow, index=True)

    story: Mapped["Story"] = relationship("Story", back_populates="updates")
    articles: Mapped[list["Article"]] = relationship("Article", secondary="story_update_articles")


class StoryUpdateArticle(Base):
    __tablename__ = "story_update_articles"
    story_update_id: Mapped[int] = mapped_column(ForeignKey("story_updates.id", ondelete="CASCADE"), primary_key=True)
    article_id: Mapped[int] = mapped_column(ForeignKey("articles.id", ondelete="CASCADE"), primary_key=True)


class StoryUpdateRead(Base):
    """
    Пользователь прочитал конкретное обновление сюжета. Нет DELETE/"отменить
    прочтение" — в отличие от UserRead (статьи), для сюжета откат в
    непрочитанное не имеет смысла: если появится новый батч статей, он и так
    вернёт сюжет в ленту сам по себе.
    """

    __tablename__ = "story_update_reads"

    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), primary_key=True)
    story_update_id: Mapped[int] = mapped_column(ForeignKey("story_updates.id", ondelete="CASCADE"), primary_key=True)
    read_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)


class Topic(Base):
    __tablename__ = "topics"

    id: Mapped[int] = mapped_column(primary_key=True, index=True)
    query: Mapped[str] = mapped_column(String(500), index=True)
    label: Mapped[str | None] = mapped_column(String(200), nullable=True)
    language: Mapped[str | None] = mapped_column(String(10), nullable=True)
    is_system: Mapped[bool] = mapped_column(Boolean, default=False)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)
    last_run_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    owner_id: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), nullable=True, index=True)

    articles: Mapped[list["Article"]] = relationship("Article", secondary="topic_articles", back_populates="topics")
    users: Mapped[list["User"]] = relationship("User", secondary="user_topics", back_populates="topics")
    owner: Mapped["User | None"] = relationship("User", foreign_keys=[owner_id], back_populates="owned_topics")

    __table_args__ = (UniqueConstraint("owner_id", "query", name="uq_topics_owner_query"),)


class TopicArticle(Base):
    __tablename__ = "topic_articles"
    topic_id: Mapped[int] = mapped_column(ForeignKey("topics.id", ondelete="CASCADE"), primary_key=True)
    article_id: Mapped[int] = mapped_column(ForeignKey("articles.id", ondelete="CASCADE"), primary_key=True)
    matched_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)


class User(Base):
    __tablename__ = "users"

    id: Mapped[int] = mapped_column(primary_key=True, index=True)
    email: Mapped[str] = mapped_column(String(255), unique=True, index=True)
    password_hash: Mapped[str] = mapped_column(String(255))
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)

    topics: Mapped[list["Topic"]] = relationship("Topic", secondary="user_topics", back_populates="users")
    owned_topics: Mapped[list["Topic"]] = relationship(
        "Topic", foreign_keys="Topic.owner_id", back_populates="owner", cascade="all, delete-orphan"
    )
    refresh_tokens: Mapped[list["RefreshToken"]] = relationship(
        "RefreshToken", back_populates="user", cascade="all, delete-orphan"
    )


class UserTopic(Base):
    __tablename__ = "user_topics"
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), primary_key=True)
    topic_id: Mapped[int] = mapped_column(ForeignKey("topics.id", ondelete="CASCADE"), primary_key=True)
    subscribed_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)


class RefreshToken(Base):
    __tablename__ = "refresh_tokens"

    id: Mapped[int] = mapped_column(primary_key=True, index=True)
    token_hash: Mapped[str] = mapped_column(String(64), unique=True, index=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    expires_at: Mapped[datetime] = mapped_column(DateTime, index=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)
    revoked_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)

    user: Mapped["User"] = relationship("User", back_populates="refresh_tokens")


class UserRead(Base):
    __tablename__ = "user_reads"

    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), primary_key=True)
    article_id: Mapped[int] = mapped_column(ForeignKey("articles.id", ondelete="CASCADE"), primary_key=True)
    read_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)


class SourceQualitySample(Base):
    """
    Один экземпляр реальной попытки извлечь текст статьи в продакшен-пайплайне
    ingestion. Копится сама по себе на
    каждом обычном discovery-прогоне, так что кандидаты в
    SOURCE_DOMAIN_DENYLIST (по domain) или на понижение веса source_type
    видны по агрегату за последние N дней, а не только когда
    кто-то вручную запустил интеграционный тест.
    """

    __tablename__ = "source_quality_samples"

    id: Mapped[int] = mapped_column(primary_key=True, index=True)
    source_type: Mapped[str | None] = mapped_column(String(20), nullable=True, index=True)
    domain: Mapped[str] = mapped_column(String(255), index=True)
    outcome: Mapped[str] = mapped_column(String(20))
    text_length: Mapped[int] = mapped_column(Integer, default=0)
    language_unknown: Mapped[bool] = mapped_column(Boolean, default=False)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow, index=True)


class UserAction(Base):
    """
    Обогащённый сигнал вовлечённости пользователя в конкретную Story — то, из
    чего считается Interest Score для персонализации.
    одна строка на пару
    (user_id, story_id), которая обновляется по мере вовлечения (не
    событийный лог отдельных действий, а текущее агрегированное состояние
    вовлечённости пользователя в эту историю).

    read_time_seconds/scroll_depth хранят максимум, а не последнее значение:
    несколько отдельных заходов пользователя в одну и ту же историю должны
    накапливать степень вовлечённости, а не даваться перезаписи более
    ранним/частичным прогрессом при повторном коротком заходе.
    """

    __tablename__ = "user_actions"

    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), primary_key=True)
    story_id: Mapped[int] = mapped_column(ForeignKey("stories.id", ondelete="CASCADE"), primary_key=True)

    opened: Mapped[bool] = mapped_column(Boolean, default=False)
    read_time_seconds: Mapped[int] = mapped_column(Integer, default=0)
    scroll_depth: Mapped[float] = mapped_column(Float, default=0.0)
    # True только после первого record_progress() — отличает "ещё не прислали
    # прогресс чтения" (read_time/scroll_depth пока просто нули по умолчанию)
    # от "подтверждённо почти не читал", иначе сразу после record_open() (до
    # какого-либо прогресса) это выглядело бы как "сразу закрыл", хотя
    # пользователь мог просто ещё не долистать до конца сессии просмотра.
    progress_reported: Mapped[bool] = mapped_column(Boolean, default=False)
    liked: Mapped[bool] = mapped_column(Boolean, default=False)
    disliked: Mapped[bool] = mapped_column(Boolean, default=False)
    bookmarked: Mapped[bool] = mapped_column(Boolean, default=False)
    shared: Mapped[bool] = mapped_column(Boolean, default=False)
    # Перешёл по ссылке на оригинальную статью-источник (а не только читал
    # саммари в приложении) — отдельный, более сильный сигнал интереса.
    opened_source: Mapped[bool] = mapped_column(Boolean, default=False)

    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)


class CanonicalTopic(Base):
    """
    Фиксированный справочник тем (не генерируется LLM, не растёт сам по
    себе) — LLM/классификатор выбирает теги из этого списка для Story, а не
    придумывает новые. Отдельно от app.core.models.Topic — тот описывает
    пользовательский discovery-запрос ("что искать"), это — таксономию для
    разметки уже найденных Story ("к какой теме относится") и персонального
    фильтра ленты. Сюда же в будущем лягут user-defined "custom_topics".
    """

    __tablename__ = "canonical_topics"

    id: Mapped[int] = mapped_column(primary_key=True, index=True)
    slug: Mapped[str] = mapped_column(String(50), unique=True, index=True)
    name: Mapped[str] = mapped_column(String(100))
    is_system: Mapped[bool] = mapped_column(Boolean, default=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)


class StoryTopic(Base):
    """Мульти-лейбл разметка: одна Story может относиться к нескольким CanonicalTopic сразу."""

    __tablename__ = "story_topics"

    story_id: Mapped[int] = mapped_column(ForeignKey("stories.id", ondelete="CASCADE"), primary_key=True)
    canonical_topic_id: Mapped[int] = mapped_column(
        ForeignKey("canonical_topics.id", ondelete="CASCADE"), primary_key=True
    )
    similarity: Mapped[float] = mapped_column(Float, default=0.0)


class UserTrigger(Base):
    """
    "Следить за: OpenAI / NVIDIA / Ukraine" — подписка пользователя на
    уведомления по конкретному Topic (тому же discovery-топику, что
    привязывается к Story.topic_id, а не к фиксированному
    CanonicalTopic — пользователь следит за конкретным своим поисковым
    топиком, системным или custom, а не за общей категорией из 20 тем).

    Отдельно от UserTopic (подписка на топик = виден в ленте): можно
    следить за топиком без уведомлений, и наоборот — Trigger Engine
    сверяется именно с этой таблицей, не с UserTopic.
    """

    __tablename__ = "user_triggers"
    __table_args__ = (UniqueConstraint("user_id", "topic_id", name="uq_user_triggers_user_topic"),)

    id: Mapped[int] = mapped_column(primary_key=True, index=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    topic_id: Mapped[int] = mapped_column(ForeignKey("topics.id", ondelete="CASCADE"), index=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)


class Notification(Base):
    """
    Создаётся Trigger Engine, когда у Story с topic_id, за которым следит
    пользователь (см. UserTrigger), появляется новый батч статей
    (StoryUpdate). trigger_id — SET NULL при удалении триггера: история
    уведомлений не должна пропадать, если пользователь потом отписался.
    """

    __tablename__ = "notifications"

    id: Mapped[int] = mapped_column(primary_key=True, index=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    trigger_id: Mapped[int | None] = mapped_column(
        ForeignKey("user_triggers.id", ondelete="SET NULL"), nullable=True, index=True
    )
    story_id: Mapped[int] = mapped_column(ForeignKey("stories.id", ondelete="CASCADE"), index=True)
    story_update_id: Mapped[int | None] = mapped_column(
        ForeignKey("story_updates.id", ondelete="SET NULL"), nullable=True
    )
    message: Mapped[str] = mapped_column(String(500))
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow, index=True)
    read_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    # Отдельно от read_at ("отметил как прочитанное" в списке уведомлений):
    # clicked_at — пользователь реально перешёл по уведомлению к Story.
    # Без этого сигнала нечем измерить, работает ли Trigger Engine, а не
    # просто шумит — см. NotificationRepository.get_engagement_stats.
    clicked_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)


class Digest(Base):
    """
    Готовый дайджест (утренний/вечерний/AI за неделю/...), собранный Digest
    Generator без какой-либо LLM-обработки — просто список лучших Story за
    период. story_ids хранит порядок и позволяет достать актуальные Story
    на момент отдачи (заголовок/summary могли обновиться уже после сборки
    дайджеста), а не замораживает их снимок в JSON.
    """

    __tablename__ = "digests"

    id: Mapped[int] = mapped_column(primary_key=True, index=True)
    digest_type: Mapped[str] = mapped_column(String(30), index=True)
    title: Mapped[str] = mapped_column(String(200))
    story_ids: Mapped[list[int]] = mapped_column(JSON, default=list)
    period_start: Mapped[datetime] = mapped_column(DateTime)
    period_end: Mapped[datetime] = mapped_column(DateTime)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow, index=True)
