"""
UserTriggerRepository.list_topic_ids_for_user — обратный индекс
"пользователь -> множество topic_id, за которыми он следит через
триггер", который compute_personalized_score (см.
tests/test_personalization_formula.py) использует, чтобы отличить
UserTrigger от простой подписки (UserTopic) в явном сигнале ленты.

Тестируется на реальном SQLite, а не фейковым репозиторием — это чистый
SQL-запрос без бизнес-логики, реальная склейка через SQLAlchemy важнее
здесь, чем в остальных unit-тестах на трекер.
"""

from sqlalchemy import create_engine
from sqlalchemy.orm import Session

from app.core.models import Base, Topic, User, UserTrigger
from app.storage.repositories.user_trigger_repository import UserTriggerRepository


def _make_engine():
    engine = create_engine("sqlite://")
    Base.metadata.create_all(engine)
    return engine


def test_list_topic_ids_for_user_returns_only_this_users_triggers() -> None:
    engine = _make_engine()
    with Session(engine) as db:
        alice = User(email="alice@example.org", password_hash="hash")
        bob = User(email="bob@example.org", password_hash="hash")
        db.add_all([alice, bob])
        db.flush()
        openai_topic = Topic(query="OpenAI", label="OpenAI")
        nvidia_topic = Topic(query="NVIDIA", label="NVIDIA")
        db.add_all([openai_topic, nvidia_topic])
        db.flush()
        db.add_all(
            [
                UserTrigger(user_id=alice.id, topic_id=openai_topic.id),
                UserTrigger(user_id=alice.id, topic_id=nvidia_topic.id),
                UserTrigger(user_id=bob.id, topic_id=nvidia_topic.id),
            ]
        )
        db.commit()

        repo = UserTriggerRepository(db)

        assert repo.list_topic_ids_for_user(alice.id) == {openai_topic.id, nvidia_topic.id}
        assert repo.list_topic_ids_for_user(bob.id) == {nvidia_topic.id}


def test_list_topic_ids_for_user_is_empty_for_a_user_with_no_triggers() -> None:
    engine = _make_engine()
    with Session(engine) as db:
        alice = User(email="alice@example.org", password_hash="hash")
        db.add(alice)
        db.commit()

        assert UserTriggerRepository(db).list_topic_ids_for_user(alice.id) == set()
