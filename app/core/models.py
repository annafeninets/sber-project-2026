from datetime import datetime

from sqlalchemy import JSON, Boolean, DateTime, Float, ForeignKey, Integer, String, Text, UniqueConstraint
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
    category: Mapped[str | None] = mapped_column(String(50), nullable=True, index=True)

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
    story_update_id: Mapped[int] = mapped_column(
        ForeignKey("story_updates.id", ondelete="CASCADE"), primary_key=True
    )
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
    story_update_id: Mapped[int] = mapped_column(
        ForeignKey("story_updates.id", ondelete="CASCADE"), primary_key=True
    )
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