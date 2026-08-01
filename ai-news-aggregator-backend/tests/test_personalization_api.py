from datetime import datetime
from types import SimpleNamespace

import pytest
from fastapi import HTTPException

from app.api import main


def _user(user_id=1):
    return SimpleNamespace(id=user_id)


# --- /triggers ---


def test_create_trigger_rejects_topic_not_visible_to_user(monkeypatch) -> None:
    other_users_topic = SimpleNamespace(id=5, is_system=False, owner_id=999, label="Чужая тема", query="q")

    class TopicRepo:
        def get_by_id(self, topic_id):
            return other_users_topic

    monkeypatch.setattr(main, "TopicRepository", lambda db: TopicRepo())

    with pytest.raises(HTTPException) as exc_info:
        main.create_trigger(main.UserTriggerCreateRequest(topicId=5), user=_user(1), db=object())
    assert exc_info.value.status_code == 404


def test_create_trigger_succeeds_for_own_topic(monkeypatch) -> None:
    topic = SimpleNamespace(id=5, is_system=False, owner_id=1, label="OpenAI", query="OpenAI")
    created = SimpleNamespace(id=42, topic_id=5, created_at=datetime.utcnow())

    class TopicRepo:
        def get_by_id(self, topic_id):
            return topic

    class TriggerRepo:
        def __init__(self, db):
            pass

        def create(self, user_id, topic_id):
            assert (user_id, topic_id) == (1, 5)
            return created

    monkeypatch.setattr(main, "TopicRepository", lambda db: TopicRepo())
    monkeypatch.setattr(main, "UserTriggerRepository", TriggerRepo)

    result = main.create_trigger(main.UserTriggerCreateRequest(topicId=5), user=_user(1), db=object())

    assert result["topicId"] == "5"
    assert result["topicLabel"] == "OpenAI"


def test_delete_trigger_404_when_not_owned_or_missing(monkeypatch) -> None:
    class TriggerRepo:
        def __init__(self, db):
            pass

        def delete(self, trigger_id, user_id):
            return False

    monkeypatch.setattr(main, "UserTriggerRepository", TriggerRepo)

    with pytest.raises(HTTPException) as exc_info:
        main.delete_trigger(999, user=_user(1), db=object())
    assert exc_info.value.status_code == 404


# --- /notifications ---


def test_list_notifications_maps_read_at_to_boolean(monkeypatch) -> None:
    unread = SimpleNamespace(
        id=1, story_id=10, message="Новое обновление", read_at=None, clicked_at=None, created_at=datetime.utcnow()
    )
    read = SimpleNamespace(
        id=2, story_id=11, message="Другое", read_at=datetime.utcnow(), clicked_at=None, created_at=datetime.utcnow()
    )

    class NotifRepo:
        def __init__(self, db):
            pass

        def list_for_user(self, user_id, unread_only, limit):
            return [unread, read]

    monkeypatch.setattr(main, "NotificationRepository", NotifRepo)

    result = main.list_notifications(unread_only=False, limit=50, user=_user(1), db=object())

    assert result[0]["read"] is False
    assert result[1]["read"] is True
    assert result[0]["clicked"] is False


def test_mark_notification_read_404_when_not_found(monkeypatch) -> None:
    class NotifRepo:
        def __init__(self, db):
            pass

        def mark_read(self, notification_id, user_id):
            return None

    monkeypatch.setattr(main, "NotificationRepository", NotifRepo)

    with pytest.raises(HTTPException) as exc_info:
        main.mark_notification_read(999, user=_user(1), db=object())
    assert exc_info.value.status_code == 404


def test_mark_notification_clicked_maps_response_and_flags_clicked_true(monkeypatch) -> None:
    clicked = SimpleNamespace(
        id=1,
        story_id=10,
        message="Новое обновление",
        read_at=datetime.utcnow(),
        clicked_at=datetime.utcnow(),
        created_at=datetime.utcnow(),
    )

    class NotifRepo:
        def __init__(self, db):
            pass

        def mark_clicked(self, notification_id, user_id):
            assert notification_id == 1
            assert user_id == 1
            return clicked

    monkeypatch.setattr(main, "NotificationRepository", NotifRepo)

    result = main.mark_notification_clicked(1, user=_user(1), db=object())

    assert result["clicked"] is True
    assert result["read"] is True


def test_mark_notification_clicked_404_when_not_found(monkeypatch) -> None:
    class NotifRepo:
        def __init__(self, db):
            pass

        def mark_clicked(self, notification_id, user_id):
            return None

    monkeypatch.setattr(main, "NotificationRepository", NotifRepo)

    with pytest.raises(HTTPException) as exc_info:
        main.mark_notification_clicked(999, user=_user(1), db=object())
    assert exc_info.value.status_code == 404


def test_notification_engagement_stats_maps_snake_case_to_camel_case(monkeypatch) -> None:
    class NotifRepo:
        def __init__(self, db):
            pass

        def get_engagement_stats(self):
            return {"total": 20, "clicked": 5, "click_rate": 0.25, "clicked_and_opened_story": 4}

    monkeypatch.setattr(main, "NotificationRepository", NotifRepo)

    result = main.get_notification_engagement_stats(_user=_user(1), db=object())

    assert result == {"total": 20, "clicked": 5, "clickRate": 0.25, "clickedAndOpenedStory": 4}


# --- /digests/{type}/latest ---


def test_get_latest_digest_404_when_none_generated_yet(monkeypatch) -> None:
    class DigestRepo:
        def __init__(self, db):
            pass

        def get_latest(self, digest_type):
            return None

    monkeypatch.setattr(main, "DigestRepository", DigestRepo)

    with pytest.raises(HTTPException) as exc_info:
        main.get_latest_digest("morning", _user=_user(1), db=object())
    assert exc_info.value.status_code == 404


def test_get_latest_digest_uses_story_update_summary_not_legacy_story_summary(monkeypatch) -> None:
    """
    Регресс: Story.summary — легаси-поле, ничего его больше не пишет с тех
    пор, как саммари переехало на StoryUpdate. Эндпоинт должен доставать
    актуальный summary из последнего StoryUpdate истории, а не из
    Story.summary (тот всегда None для любой истории, созданной уже после
    рефакторинга StoryUpdate).
    """
    digest = SimpleNamespace(
        id=1,
        digest_type="morning",
        title="Утренний дайджест",
        period_start=datetime.utcnow(),
        period_end=datetime.utcnow(),
        created_at=datetime.utcnow(),
        story_ids=[10],
    )
    # Story.summary нарочно None — как оно и есть в реальности после рефакторинга.
    story = SimpleNamespace(id=10, title="Событие", summary=None)
    latest_update = SimpleNamespace(summary="Актуальное саммари из StoryUpdate.")

    class DigestRepo:
        def __init__(self, db):
            pass

        def get_latest(self, digest_type):
            return digest

        def stories_for_digest(self, digest):
            return [story]

    class StoryRepo:
        def __init__(self, db):
            pass

        def get_latest_update(self, story_id):
            assert story_id == 10
            return latest_update

    monkeypatch.setattr(main, "DigestRepository", DigestRepo)
    monkeypatch.setattr(main, "StoryRepository", StoryRepo)

    result = main.get_latest_digest("morning", _user=_user(1), db=object())

    assert result["stories"][0]["summary"] == "Актуальное саммари из StoryUpdate."


def test_get_latest_digest_summary_is_none_when_story_has_no_update(monkeypatch) -> None:
    digest = SimpleNamespace(
        id=1,
        digest_type="morning",
        title="Утренний дайджест",
        period_start=datetime.utcnow(),
        period_end=datetime.utcnow(),
        created_at=datetime.utcnow(),
        story_ids=[10],
    )
    story = SimpleNamespace(id=10, title="Событие", summary=None)

    class DigestRepo:
        def __init__(self, db):
            pass

        def get_latest(self, digest_type):
            return digest

        def stories_for_digest(self, digest):
            return [story]

    class StoryRepo:
        def __init__(self, db):
            pass

        def get_latest_update(self, story_id):
            return None

    monkeypatch.setattr(main, "DigestRepository", DigestRepo)
    monkeypatch.setattr(main, "StoryRepository", StoryRepo)

    result = main.get_latest_digest("morning", _user=_user(1), db=object())

    assert result["stories"][0]["summary"] is None
