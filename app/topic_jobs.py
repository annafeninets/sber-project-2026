import uuid

from celery.result import AsyncResult

from app.config.settings import settings
from app.storage.redis import redis_client
from app.worker import celery_app


def enqueue_topic(topic_id: int, limit: int) -> tuple[str, str]:
    task_id = str(uuid.uuid4())
    if not redis_client.acquire_topic_job(topic_id, task_id, settings.TOPIC_JOB_LOCK_SECONDS):
        return redis_client.get_topic_job(topic_id) or "unknown", "already_running"
    try:
        celery_app.send_task("news.run_topic", args=[topic_id, limit], task_id=task_id)
    except Exception:
        redis_client.release_topic_job(topic_id, task_id)
        raise
    return task_id, "queued"


def get_job_status(task_id: str) -> dict[str, object]:
    result = AsyncResult(task_id, app=celery_app)
    state = result.state.upper()
    status = {
        "PENDING": "queued",
        "RECEIVED": "queued",
        "STARTED": "started",
        "PROGRESS": "progress",
        "SUCCESS": "success",
        "FAILURE": "failure",
        "RETRY": "retrying",
        "REVOKED": "cancelled",
    }.get(state, state.lower())
    payload: dict[str, object] = {"taskId": task_id, "status": status}
    if isinstance(result.info, dict):
        for key in ("phase", "progress", "message"):
            if key in result.info:
                payload[key] = result.info[key]
    if result.successful():
        payload["result"] = result.result
        payload.update({"phase": "complete", "progress": 100, "message": "Лента обновлена"})
    elif result.failed():
        payload.update(
            {
                "phase": "failed",
                "progress": payload.get("progress", 0),
                "error": "Не удалось обновить ленту. Попробуйте ещё раз; если ошибка повторится, обратитесь к администратору.",
            }
        )
    return payload
