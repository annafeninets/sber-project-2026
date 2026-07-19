from types import SimpleNamespace

from app.api import main


class FakeTopicRepository:
    def __init__(self, db):
        self.db = db

    def get_by_id(self, topic_id):
        return SimpleNamespace(id=topic_id, is_system=True, owner_id=None) if topic_id == 7 else None


def test_topic_run_is_queued_in_worker(monkeypatch) -> None:
    monkeypatch.setattr(main, "TopicRepository", FakeTopicRepository)
    monkeypatch.setattr(main, "enqueue_topic", lambda topic_id, limit: ("task-123", "queued"))

    response = main.run_topic_now(7, limit=20, user=SimpleNamespace(id=1), db=object())

    assert response == {"topicId": "7", "taskId": "task-123", "status": "queued"}


def test_duplicate_topic_run_returns_existing_task(monkeypatch) -> None:
    monkeypatch.setattr(main, "TopicRepository", FakeTopicRepository)
    monkeypatch.setattr(main, "enqueue_topic", lambda topic_id, limit: ("task-existing", "already_running"))

    response = main.run_topic_now(7, limit=20, user=SimpleNamespace(id=1), db=object())

    assert response["taskId"] == "task-existing"
    assert response["status"] == "already_running"
