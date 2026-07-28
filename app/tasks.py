"""
Хранилище статусов фоновых задач POST /discovery/search — на Redis, с TTL.

Раньше это был словарь в памяти процесса: терялся при рестарте uvicorn и не
работал бы корректно с несколькими воркерами/репликами (у каждого — свой,
несинхронизированный словарь: воркер, принявший исходный POST, мог оказаться
не тем воркером, который примет последующий GET на статус). Redis уже
используется в проекте для похожих по духу вещей — то же самое решение здесь, без
привязки к конкретному процессу.
"""

import uuid
from enum import StrEnum
from typing import Any

from app.config.settings import settings
from app.storage.redis import redis_client


class TaskStatus(StrEnum):
    PENDING = "pending"
    RUNNING = "running"
    DONE = "done"
    FAILED = "failed"


class TaskStore:
    def create(self) -> str:
        task_id = uuid.uuid4().hex
        self._save(task_id, {"status": TaskStatus.PENDING, "result": None, "error": None})
        return task_id

    def set_running(self, task_id: str) -> None:
        task = redis_client.get_task_status(task_id)
        if task is None:
            return
        task["status"] = TaskStatus.RUNNING
        self._save(task_id, task)

    def set_done(self, task_id: str, result: Any) -> None:
        task = redis_client.get_task_status(task_id)
        if task is None:
            return
        task["status"] = TaskStatus.DONE
        task["result"] = result
        self._save(task_id, task)

    def set_failed(self, task_id: str, error: Exception) -> None:
        task = redis_client.get_task_status(task_id)
        if task is None:
            return
        task["status"] = TaskStatus.FAILED
        task["error"] = str(error)
        self._save(task_id, task)

    def get(self, task_id: str) -> dict[str, Any] | None:
        return redis_client.get_task_status(task_id)

    def _save(self, task_id: str, payload: dict[str, Any]) -> None:
        redis_client.set_task_status(task_id, payload, settings.DISCOVERY_SEARCH_TASK_TTL_SECONDS)


task_store = TaskStore()
