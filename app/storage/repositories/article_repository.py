from sqlalchemy import select, update
from app.core.models import Article
from app.core.schemas import ArticleCreate
from .base import BaseRepository
from typing import List, Optional, Sequence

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

    def update_embedding(self, article_id: int, embedding_id: str) -> Optional[Article]:
        stmt = update(Article).where(Article.id == article_id).values(embedding_id=embedding_id)
        self.db.execute(stmt)
        self.commit()
        return self.get_by_id(article_id)

    def get_by_id(self, article_id: int) -> Optional[Article]:
        return self.db.get(Article, article_id)

    def list_recent(self, limit: int = 100) -> Sequence[Article]:
        stmt = select(Article).order_by(Article.created_at.desc()).limit(limit)
        return self.db.execute(stmt).scalars().all()
    def get_recent(
        self, 
        limit: int = 50, 
        source: Optional[str] = None, 
        language: Optional[str] = None
    ) -> List[Article]:
        """Получить последние статьи"""
        query = self.db.query(Article).order_by(Article.created_at.desc())
        
        if source:
            query = query.filter(Article.source == source)
        if language:
            query = query.filter(Article.language == language)
            
        return query.limit(limit).all()