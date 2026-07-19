from app import topic_jobs


class FakeResult:
    state = "PROGRESS"
    info = {"phase": "translating", "progress": 52, "message": "Переводим статьи"}
    result = None

    def successful(self):
        return False

    def failed(self):
        return False


def test_job_status_exposes_safe_progress(monkeypatch) -> None:
    monkeypatch.setattr(topic_jobs, "AsyncResult", lambda task_id, app: FakeResult())

    status = topic_jobs.get_job_status("task-1")

    assert status == {
        "taskId": "task-1",
        "status": "progress",
        "phase": "translating",
        "progress": 52,
        "message": "Переводим статьи",
    }
