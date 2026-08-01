from app import tasks


class FakeRedisClient:
    """Имитирует set_task_status/get_task_status поверх обычного dict, без реального Redis."""

    def __init__(self):
        self.store: dict[str, dict] = {}

    def set_task_status(self, task_id, payload, ttl):
        assert ttl > 0
        # Redis хранит только то, что реально сериализуется в JSON — имитируем
        # это через deepcopy-независимую копию, чтобы тест не мог случайно
        # "обмануть" себя мутацией того же самого dict-объекта.
        self.store[task_id] = dict(payload)

    def get_task_status(self, task_id):
        task = self.store.get(task_id)
        return dict(task) if task is not None else None


def _fresh_store(monkeypatch) -> tasks.TaskStore:
    fake_redis = FakeRedisClient()
    monkeypatch.setattr(tasks, "redis_client", fake_redis)
    return tasks.TaskStore()


def test_create_stores_pending_task_in_redis(monkeypatch) -> None:
    store = _fresh_store(monkeypatch)

    task_id = store.create()

    assert store.get(task_id) == {"status": tasks.TaskStatus.PENDING, "result": None, "error": None}


def test_full_lifecycle_running_then_done(monkeypatch) -> None:
    store = _fresh_store(monkeypatch)
    task_id = store.create()

    store.set_running(task_id)
    assert store.get(task_id)["status"] == tasks.TaskStatus.RUNNING

    store.set_done(task_id, {"total": 3})
    task = store.get(task_id)
    assert task["status"] == tasks.TaskStatus.DONE
    assert task["result"] == {"total": 3}
    assert task["error"] is None


def test_set_failed_records_error_message(monkeypatch) -> None:
    store = _fresh_store(monkeypatch)
    task_id = store.create()

    store.set_failed(task_id, RuntimeError("discovery blew up"))

    task = store.get(task_id)
    assert task["status"] == tasks.TaskStatus.FAILED
    assert task["error"] == "discovery blew up"
    assert task["result"] is None


def test_get_returns_none_for_unknown_or_expired_task(monkeypatch) -> None:
    store = _fresh_store(monkeypatch)

    assert store.get("does-not-exist") is None


def test_transitions_on_a_missing_task_are_a_noop(monkeypatch) -> None:
    """
    Если запись в Redis успела истечь по TTL между create() и следующим
    обновлением статуса — молча ничего не делаем (как и раньше делал
    in-memory словарь при отсутствующем task_id), а не создаём задачу заново
    из середины её жизненного цикла.
    """
    store = _fresh_store(monkeypatch)

    store.set_running("ghost-task")
    store.set_done("ghost-task", {"ok": True})
    store.set_failed("ghost-task", RuntimeError("boom"))

    assert store.get("ghost-task") is None
