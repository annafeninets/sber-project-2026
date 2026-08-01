from collections.abc import Sequence

from sqlalchemy import select, update

from app.core.models import Article
from app.core.schemas import ArticleCreate

from .base import BaseRepository


class ArticleRepository(BaseRepository):
    def get_by_url(self, url: str):
        return self.db.query(Article).filter(Article.url == url).first()

    def get_by_hash(self, hash_value: str):
        return self.db.query(Article).filter(Article.hash == hash_value).first()

    def create(self, article_data: ArticleCreate) -> Article:
        db_article = Article(**article_data.model_dump(exclude_unset=True))
        self.db.add(db_article)
        self.commit()
        return db_article

    def update_embedding(self, article_id: int, embedding_id: str) -> Article | None:
        stmt = update(Article).where(Article.id == article_id).values(embedding_id=embedding_id)
        self.db.execute(stmt)
        self.commit()
        return self.get_by_id(article_id)

    def get_by_id(self, article_id: int) -> Article | None:
        return self.db.get(Article, article_id)

    def get_by_ids(self, article_ids: list[int]) -> dict[int, Article]:
        """Один batch-запрос вместо N отдельных get_by_id — для /search, где на каждый хит из Qdrant нужна статья из Postgres."""
        if not article_ids:
            return {}
        stmt = select(Article).where(Article.id.in_(article_ids))
        return {article.id: article for article in self.db.execute(stmt).scalars().all()}

    def list_recent(self, limit: int = 100) -> Sequence[Article]:
        stmt = select(Article).order_by(Article.created_at.desc()).limit(limit)
        return self.db.execute(stmt).scalars().all()

    def list_without_embedding(self, limit: int = 100) -> Sequence[Article]:
        stmt = (
            select(Article)
            .where(Article.embedding_id.is_(None), Article.content.is_not(None))
            .order_by(Article.created_at.asc())
            .limit(limit)
        )
        return self.db.execute(stmt).scalars().all()

    def get_recent(self, limit: int = 50, source: str | None = None, language: str | None = None) -> list[Article]:
        """Получить последние статьи"""
        query = self.db.query(Article).order_by(Article.created_at.desc())

        if source:
            query = query.filter(Article.source == source)
        if language:
            query = query.filter(Article.language == language)

        return query.limit(limit).all()
