"""
Тесты Trigger Engine (app.trigger_engine): "Следить за: OpenAI / NVIDIA /
Ukraine" — Story Updated -> Topic == UserTrigger? -> Notification.

check_triggers_for_story принимает db явно и не открывает соединение сама,
поэтому тестируется как чистая функция с фейковыми репозиториями (тот же
приём, что и test_personalization_api.py). check_triggers_for_stories
дополнительно открывает get_db()/StoryRepository сама — для неё
подменяются get_db (через nullcontext) и StoryRepository.
"""

from contextlib import nullcontext
from types import SimpleNamespace

from app import trigger_engine


def _story(topic_id=7, topic="OpenAI", title="OpenAI выпустила новую модель", story_id=10):
    return SimpleNamespace(id=story_id, topic_id=topic_id, topic=topic, title=title)


def _update(update_id=100):
    return SimpleNamespace(id=update_id)


class FakeUserTriggerRepo:
    """user_ids_for_topic и триггеры настраиваются через классовые атрибуты в каждом тесте."""

    def __init__(self, db):
        pass

    def list_user_ids_for_topic(self, topic_id):
        return self.user_ids_by_topic.get(topic_id, [])

    def get_for_user_topic(self, user_id, topic_id):
        return self.triggers.get((user_id, topic_id))


class FakeNotificationRepo:
    def __init__(self, db):
        self.created = []

    def exists_for_update(self, user_id, story_update_id):
        return (user_id, story_update_id) in self.already_notified

    def create(self, *, user_id, story_id, story_update_id, trigger_id, message):
        notification = SimpleNamespace(
            user_id=user_id, story_id=story_id, story_update_id=story_update_id, trigger_id=trigger_id, message=message
        )
        self.created.append(notification)
        return notification


def _install(monkeypatch, user_ids_by_topic, triggers=None, already_notified=None):
    FakeUserTriggerRepo.user_ids_by_topic = user_ids_by_topic
    FakeUserTriggerRepo.triggers = triggers or {}
    FakeNotificationRepo.already_notified = already_notified or set()
    monkeypatch.setattr(trigger_engine, "UserTriggerRepository", FakeUserTriggerRepo)
    monkeypatch.setattr(trigger_engine, "NotificationRepository", FakeNotificationRepo)


# --- check_triggers_for_story ---


def test_no_notification_when_story_has_no_discovery_topic(monkeypatch) -> None:
    """Story без topic_id (например, из background-режима) — Trigger Engine не должен даже трогать репозитории."""

    class ExplodingRepo:
        def __init__(self, db):
            raise AssertionError("repository must not be constructed when story.topic_id is None")

    monkeypatch.setattr(trigger_engine, "UserTriggerRepository", ExplodingRepo)
    monkeypatch.setattr(trigger_engine, "NotificationRepository", ExplodingRepo)

    result = trigger_engine.check_triggers_for_story(object(), _story(topic_id=None), _update())

    assert result == []


def test_no_notification_when_nobody_follows_the_topic(monkeypatch) -> None:
    _install(monkeypatch, user_ids_by_topic={})

    result = trigger_engine.check_triggers_for_story(object(), _story(topic_id=7), _update())

    assert result == []


def test_creates_a_notification_for_each_following_user(monkeypatch) -> None:
    _install(
        monkeypatch,
        user_ids_by_topic={7: [1, 2]},
        triggers={(1, 7): SimpleNamespace(id=101), (2, 7): SimpleNamespace(id=102)},
    )

    result = trigger_engine.check_triggers_for_story(object(), _story(topic_id=7, story_id=10), _update(update_id=100))

    assert len(result) == 2
    assert {n.user_id for n in result} == {1, 2}
    assert all(n.story_id == 10 and n.story_update_id == 100 for n in result)
    assert {n.trigger_id for n in result} == {101, 102}


def test_skips_users_who_already_have_a_notification_for_this_update(monkeypatch) -> None:
    """
    Идемпотентность: Trigger Engine может быть вызван повторно за один и
    тот же StoryUpdate — не плодит дубликаты уведомлений об одном и том же
    событии.
    """
    _install(
        monkeypatch,
        user_ids_by_topic={7: [1, 2]},
        triggers={(1, 7): SimpleNamespace(id=101), (2, 7): SimpleNamespace(id=102)},
        already_notified={(1, 100)},
    )

    result = trigger_engine.check_triggers_for_story(object(), _story(topic_id=7), _update(update_id=100))

    assert len(result) == 1
    assert result[0].user_id == 2


def test_notification_message_mentions_topic_label_and_story_title(monkeypatch) -> None:
    _install(monkeypatch, user_ids_by_topic={7: [1]}, triggers={(1, 7): SimpleNamespace(id=101)})

    result = trigger_engine.check_triggers_for_story(
        object(), _story(topic_id=7, topic="OpenAI", title="OpenAI выпустила новую модель"), _update()
    )

    assert "OpenAI" in result[0].message
    assert "OpenAI выпустила новую модель" in result[0].message


def test_notification_falls_back_to_generic_label_when_story_topic_is_empty(monkeypatch) -> None:
    _install(monkeypatch, user_ids_by_topic={7: [1]}, triggers={(1, 7): SimpleNamespace(id=101)})

    result = trigger_engine.check_triggers_for_story(object(), _story(topic_id=7, topic=None), _update())

    assert "теме" in result[0].message


def test_notification_trigger_id_is_none_when_the_trigger_was_deleted_meanwhile(monkeypatch) -> None:
    """get_for_user_topic может не найти триггер (удалён между list_user_ids_for_topic и этим вызовом) — trigger_id=None, не падаем."""
    _install(monkeypatch, user_ids_by_topic={7: [1]}, triggers={})

    result = trigger_engine.check_triggers_for_story(object(), _story(topic_id=7), _update())

    assert result[0].trigger_id is None


# --- check_triggers_for_stories (orchestrator: get_db + StoryRepository) ---


def test_check_triggers_for_stories_short_circuits_on_empty_list(monkeypatch) -> None:
    def exploding_get_db():
        raise AssertionError("get_db must not be called for an empty story_ids list")

    monkeypatch.setattr(trigger_engine, "get_db", exploding_get_db)

    assert trigger_engine.check_triggers_for_stories([]) == 0


def test_check_triggers_for_stories_skips_missing_story_or_update(monkeypatch) -> None:
    class FakeStoryRepo:
        def __init__(self, db):
            pass

        def get_by_id(self, story_id):
            return {10: _story(story_id=10), 30: _story(story_id=30)}.get(story_id)

        def get_latest_update(self, story_id):
            return {10: _update()}.get(story_id)

    _install(monkeypatch, user_ids_by_topic={7: [1]}, triggers={(1, 7): SimpleNamespace(id=101)})
    monkeypatch.setattr(trigger_engine, "StoryRepository", FakeStoryRepo)
    monkeypatch.setattr(trigger_engine, "get_db", lambda: nullcontext(object()))

    # 10 существует с апдейтом; 20 не найдена; 30 найдена, но без апдейта.
    total = trigger_engine.check_triggers_for_stories([10, 20, 30])

    assert total == 1


def test_check_triggers_for_stories_sums_notifications_across_stories(monkeypatch) -> None:
    class FakeStoryRepo:
        def __init__(self, db):
            pass

        def get_by_id(self, story_id):
            return _story(topic_id=7, story_id=story_id)

        def get_latest_update(self, story_id):
            return _update(update_id=story_id * 100)

    _install(
        monkeypatch,
        user_ids_by_topic={7: [1, 2]},
        triggers={(1, 7): SimpleNamespace(id=101), (2, 7): SimpleNamespace(id=102)},
    )
    monkeypatch.setattr(trigger_engine, "StoryRepository", FakeStoryRepo)
    monkeypatch.setattr(trigger_engine, "get_db", lambda: nullcontext(object()))

    total = trigger_engine.check_triggers_for_stories([10, 20])

    assert total == 4  # 2 подписчика x 2 истории
