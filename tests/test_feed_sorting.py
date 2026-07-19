from datetime import datetime, timedelta

from sqlalchemy import create_engine
from sqlalchemy.orm import Session

from app.core.models import Article, Base, Topic, TopicArticle, User
from app.storage.repositories.topic_repository import TopicRepository


def test_feed_is_date_first_by_default_and_can_sort_by_importance() -> None:
    engine = create_engine("sqlite://")
    Base.metadata.create_all(engine)
    now = datetime.utcnow()
    with Session(engine) as db:
        user = User(email="feed@example.org", password_hash="hash")
        db.add(user)
        db.flush()
        topic = Topic(query="Технологии", label="Технологии", owner_id=user.id)
        db.add(topic)
        db.flush()
        fresh = Article(
            url="https://example.org/fresh",
            title="Свежая публикация",
            content="Свежий текст",
            summary="Свежая сводка",
            language="ru",
            published_date=now,
            importance_score=0.2,
            source="Источник A",
        )
        important = Article(
            url="https://example.org/important",
            title="Важная публикация",
            content="Важный текст",
            summary="Важная сводка",
            language="ru",
            published_date=now - timedelta(days=1),
            importance_score=0.9,
            source="Источник B",
        )
        db.add_all([fresh, important])
        db.flush()
        db.add_all(
            [
                TopicArticle(topic_id=topic.id, article_id=fresh.id),
                TopicArticle(topic_id=topic.id, article_id=important.id),
            ]
        )
        db.commit()

        repository = TopicRepository(db)
        newest, _ = repository.get_articles_page(topic.id, 0, 20)
        by_importance, _ = repository.get_articles_page(topic.id, 0, 20, sort="important")
        searched, total = repository.get_articles_page(topic.id, 0, 20, query="Важная")

        assert [article.id for article in newest] == [fresh.id, important.id]
        assert [article.id for article in by_importance] == [important.id, fresh.id]
        assert total == 1
        assert searched[0].id == important.id
        assert repository.list_sources(topic.id) == ["Источник A", "Источник B"]
