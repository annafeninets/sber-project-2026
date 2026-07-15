"""
Минимальное in-memory хранилище статусов фоновых задач.

Достаточно для одного uvicorn-воркера (текущий деплой — reload=False, 1 процесс).
Если позже появятся несколько воркеров/реплик — переехать на Redis (он уже есть
в проекте), просто заменить словарь на redis_client с TTL на ключах.
"""
import uuid
from enum import Enum
from typing import Any, Dict, Optional


class TaskStatus(str, Enum):
    PENDING = "pending"
    RUNNING = "running"
    DONE = "done"
    FAILED = "failed"


class TaskStore:
    def __init__(self):
        self._tasks: Dict[str, Dict[str, Any]] = {}

    def create(self) -> str:
        task_id = uuid.uuid4().hex
        self._tasks[task_id] = {"status": TaskStatus.PENDING, "result": None, "error": None}
        return task_id

    def set_running(self, task_id: str) -> None:
        if task_id in self._tasks:
            self._tasks[task_id]["status"] = TaskStatus.RUNNING

    def set_done(self, task_id: str, result: Any) -> None:
        if task_id in self._tasks:
            self._tasks[task_id]["status"] = TaskStatus.DONE
            self._tasks[task_id]["result"] = result

    def set_failed(self, task_id: str, error: Exception) -> None:
        if task_id in self._tasks:
            self._tasks[task_id]["status"] = TaskStatus.FAILED
            self._tasks[task_id]["error"] = str(error)

    def get(self, task_id: str) -> Optional[Dict[str, Any]]:
        return self._tasks.get(task_id)


task_store = TaskStore()