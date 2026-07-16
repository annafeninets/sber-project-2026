import pytest
from fastapi import BackgroundTasks

from app.api import main


class FakeTopicRepository:
    def __init__(self, db):
        pass

    def get_by_id(self, topic_id):
        return object() if topic_id == 7 else None


@pytest.mark.asyncio
async def test_topic_run_is_queued_without_waiting_for_discovery(monkeypatch) -> None:
    background_tasks = BackgroundTasks()
    main.running_topic_ids.clear()
    monkeypatch.setattr(main, "TopicRepository", FakeTopicRepository)

    response = await main.run_topic_now(7, background_tasks, limit=20, db=object())

    assert response == {"topic_id": 7, "status": "started"}
    assert len(background_tasks.tasks) == 1
    assert 7 in main.running_topic_ids
    main.running_topic_ids.clear()


@pytest.mark.asyncio
async def test_duplicate_topic_run_is_not_queued_twice(monkeypatch) -> None:
    background_tasks = BackgroundTasks()
    main.running_topic_ids.clear()
    main.running_topic_ids.add(7)
    monkeypatch.setattr(main, "TopicRepository", FakeTopicRepository)

    response = await main.run_topic_now(7, background_tasks, limit=20, db=object())

    assert response == {"topic_id": 7, "status": "already_running"}
    assert background_tasks.tasks == []
    main.running_topic_ids.clear()
