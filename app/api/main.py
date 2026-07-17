import hmac
from contextlib import asynccontextmanager

import uvicorn
from fastapi import BackgroundTasks, Depends, FastAPI, HTTPException, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse, PlainTextResponse
from pydantic import BaseModel
from sqlalchemy import text

from app.api import auth as auth_router_module
from app.api.deps import get_db, require_self
from app.config.logging import logger
from app.config.settings import settings
from app.core.models import User
from app.core.schemas import ArticleResponse, TopicResponse, UserResponse
from app.opencode_runner import (
    OpenCodeError,
    OpenCodeInvalidOutputError,
    OpenCodeTimeoutError,
    run_opencode_news_summary,
)
from app.pipeline import run_all_active_topics, run_search, run_topic
from app.processing.embeddings import embedding_model
from app.scheduler import start_scheduler, stop_scheduler
from app.schemas import SummarizeNewsRequest
from app.storage.postgres import engine
from app.storage.qdrant import qdrant_client
from app.storage.redis import redis_client
from app.storage.repositories.article_repository import ArticleRepository
from app.storage.repositories.story_repository import StoryRepository
from app.storage.repositories.topic_repository import TopicRepository
from app.storage.repositories.user_repository import UserRepository
from app.tasks import task_store


@asynccontextmanager
async def lifespan(_app: FastAPI):
    # AsyncIOScheduler needs to be started/stopped in the same event loop
    # uvicorn is running - that's the whole reason app/scheduler.py uses
    # AsyncIOScheduler instead of BackgroundScheduler. start_scheduler() is a
    # no-op if ENABLE_SCHEDULER=False.
    start_scheduler()
    try:
        yield
    finally:
        stop_scheduler()


app = FastAPI(
    title="AI News Aggregator API",
    docs_url=None if settings.APP_ENV == "production" else "/docs",
    redoc_url=None if settings.APP_ENV == "production" else "/redoc",
    lifespan=lifespan,
)

if settings.APP_ENV == "production" and settings.JWT_SECRET_KEY == "insecure-dev-secret-change-me-in-env":
    # Не роняем процесс мгновенно (это может быть первый деплой, который ещё
    # донастраивается), но громко предупреждаем — с дефолтным секретом
    # кто угодно может подделать access/refresh токены любого пользователя.
    logger.warning(
        "JWT_SECRET_KEY использует небезопасное значение по умолчанию в production! "
        "Немедленно задайте случайную строку через .env (JWT_SECRET_KEY)."
    )

running_topic_ids: set[int] = set()

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origin_list,
    allow_credentials=bool(settings.cors_origin_list),
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(auth_router_module.router)


@app.middleware("http")
async def require_api_key(request: Request, call_next):
    public_paths = {"/health", "/health/live", "/docs", "/redoc", "/openapi.json"}
    if settings.API_KEY and request.url.path not in public_paths:
        provided = request.headers.get("X-API-Key", "")
        if not hmac.compare_digest(provided, settings.API_KEY):
            return JSONResponse(status_code=401, content={"detail": "Invalid or missing API key"})
    return await call_next(request)


@app.get("/articles")
async def get_articles(
    limit: int = 50,
    source: str | None = None,
    db=Depends(get_db),
):
    """Последние русскоязычные статьи с возможностью фильтрации по источнику."""
    repo = ArticleRepository(db)
    articles = repo.get_recent(limit=limit, source=source, language="ru")
    return {"total": len(articles), "articles": articles}


@app.get("/articles/{article_id}", response_model=ArticleResponse)
async def get_article(article_id: int, db=Depends(get_db)):
    article = ArticleRepository(db).get_by_id(article_id)
    if not article or article.language != "ru":
        raise HTTPException(status_code=404, detail="Article not found")
    return article


@app.get("/stories")
async def get_stories(limit: int = 20, db=Depends(get_db)):
    """Получить сохранённые истории (кластеры статей), уже построенные discovery-пайплайном"""
    repo = StoryRepository(db)
    stories = repo.list_recent(limit=limit)

    result = []
    for s in stories:
        russian_articles = [article for article in s.articles if article.language == "ru"]
        if not russian_articles:
            continue
        result.append(
            {
                "id": s.id,
                "title": s.title,
                "summary": s.summary,
                "topic": s.topic,
                "cluster_id": s.cluster_id,
                "created_at": s.created_at,
                "updated_at": s.updated_at,
                "size": len(russian_articles),
                "articles": [
                    {
                        "id": a.id,
                        "title": a.title,
                        "url": a.url,
                        "source": a.source,
                        "language": a.language,
                        "original_language": a.original_language,
                    }
                    for a in russian_articles
                ],
            }
        )

    return {"total_stories": len(result), "stories": result}


@app.get("/search")
async def semantic_search(
    query: str,
    limit: int = 10,
    score_threshold: float = 0.3,
    db=Depends(get_db),
):
    """
    Семантический поиск по уже собранным статьям через Qdrant.
    score_threshold — минимальная косинусная схожесть (0..1)
    """
    if not query.strip():
        raise HTTPException(status_code=400, detail="query не может быть пустым")

    query_vector = embedding_model.get_embedding(query)
    hits = qdrant_client.search_similar(
        query_vector=query_vector,
        limit=limit,
        score_threshold=score_threshold,
    )

    repo = ArticleRepository(db)
    results = []
    for hit in hits:
        payload = hit.get("payload", {}) or {}
        article_id = payload.get("article_id")
        article = repo.get_by_id(article_id) if article_id else None
        language = article.language if article else payload.get("language")
        if language != "ru":
            continue

        results.append(
            {
                "score": hit.get("score"),
                "article_id": article_id,
                "title": article.title if article else payload.get("title"),
                "url": article.url if article else payload.get("url"),
                "source": article.source if article else payload.get("source"),
                "language": language,
                "original_language": article.original_language if article else payload.get("original_language"),
                "content_preview": (article.content[:500] if article and article.content else None),
                "published_date": article.published_date if article else None,
            }
        )

    return {"query": query, "total": len(results), "results": results}


@app.get("/health/live")
def health_live() -> dict[str, str]:
    return {"status": "ok"}


@app.get("/health")
def health():
    checks = {}
    try:
        with engine.connect() as connection:
            connection.execute(text("SELECT 1"))
        checks["postgres"] = "ok"
    except Exception:
        checks["postgres"] = "unavailable"

    try:
        redis_client.ping()
        checks["redis"] = "ok"
    except Exception:
        checks["redis"] = "unavailable"

    try:
        qdrant_client.ping()
        checks["qdrant"] = "ok"
    except Exception:
        checks["qdrant"] = "unavailable"

    healthy = all(status == "ok" for status in checks.values())
    content = {"status": "healthy" if healthy else "unhealthy", "services": checks}
    return JSONResponse(status_code=200 if healthy else 503, content=content)


# ---------------------------------------------------------------------------
# Централизованный discovery: поиск по запросу пользователя + база топиков
# ---------------------------------------------------------------------------


class SearchRequest(BaseModel):
    query: str
    limit: int = 50


class TopicCreateRequest(BaseModel):
    query: str
    label: str | None = None
    language: str | None = None
    is_system: bool = False


@app.post("/discovery/search")
async def discovery_search(payload: SearchRequest, background_tasks: BackgroundTasks):
    """
    Пользователь вводит запрос -> сразу получает task_id, а сам цикл discovery
    (поиск -> скачивание -> embeddings -> Qdrant -> кластеризация -> саммаризация)
    уходит в фон. Статус и результат — через GET /discovery/search/{task_id}.

    Поисковые источники ищут именно по этому query, фиды просто добавляют
    последние новости; результат привязывается к топику с этим query
    (повторный поиск по той же теме копит статьи в один и тот же пул).
    """
    if not payload.query.strip():
        raise HTTPException(status_code=400, detail="query не может быть пустым")

    task_id = task_store.create()
    background_tasks.add_task(_run_discovery_search_task, task_id, payload.query, payload.limit)
    return {"task_id": task_id, "status": "started"}


async def _run_discovery_search_task(task_id: str, query: str, limit: int) -> None:
    task_store.set_running(task_id)
    try:
        result = await run_search(query=query, limit=limit)
        task_store.set_done(task_id, result)
    except Exception as e:
        logger.error(f"discovery/search task {task_id} failed: {e}")
        task_store.set_failed(task_id, e)


@app.get("/discovery/search/{task_id}")
async def get_discovery_search_status(task_id: str):
    """Статус и (когда готов) результат фоновой задачи, запущенной POST /discovery/search."""
    task = task_store.get(task_id)
    if not task:
        raise HTTPException(status_code=404, detail="Task not found")
    return {"task_id": task_id, **task}


@app.post("/topics", response_model=TopicResponse)
async def create_topic(payload: TopicCreateRequest, db=Depends(get_db)):
    """
    Создать топик (для предустановленных тем — is_system=True).
    Если топик с таким query уже есть — вернёт существующий.
    """
    repo = TopicRepository(db)
    topic = repo.get_or_create(query=payload.query, label=payload.label, is_system=payload.is_system)
    topic.language = "ru"
    repo.commit()
    return topic


@app.get("/topics", response_model=list[TopicResponse])
async def list_topics(system_only: bool = False, active_only: bool = False, db=Depends(get_db)):
    """
    Список топиков. system_only=True — только предустановленные (для экрана
    выбора тем при регистрации).
    """
    repo = TopicRepository(db)
    if system_only:
        return list(repo.list_system_topics())
    return list(repo.list_all(only_active=active_only))


@app.get("/topics/{topic_id}/articles")
async def get_topic_articles(topic_id: int, limit: int = 50, db=Depends(get_db)):
    """Статьи, накопленные по конкретному топику — то, что видит подписанный пользователь."""
    repo = TopicRepository(db)
    articles = repo.get_articles(topic_id, limit=limit)
    return {"topic_id": topic_id, "total": len(articles), "articles": articles}


@app.patch("/topics/{topic_id}", response_model=TopicResponse)
async def update_topic(topic_id: int, is_active: bool, db=Depends(get_db)):
    """Включить/выключить топик для планового discovery."""
    repo = TopicRepository(db)
    topic = repo.set_active(topic_id, is_active)
    if not topic:
        raise HTTPException(status_code=404, detail="Topic not found")
    return topic


@app.delete("/topics/{topic_id}")
async def delete_topic(topic_id: int, db=Depends(get_db)):
    repo = TopicRepository(db)
    if not repo.delete(topic_id):
        raise HTTPException(status_code=404, detail="Topic not found")
    return {"deleted": topic_id}


async def _run_topic_in_background(topic_id: int, limit: int) -> None:
    try:
        await run_topic(topic_id=topic_id, limit=limit)
    except Exception:
        logger.exception(f"Background discovery failed for topic {topic_id}")
    finally:
        running_topic_ids.discard(topic_id)


@app.post("/topics/{topic_id}/run", status_code=202)
async def run_topic_now(topic_id: int, background_tasks: BackgroundTasks, limit: int = 20, db=Depends(get_db)):
    """Поставить discovery по топику в фоновую очередь и сразу вернуть управление клиенту."""
    if not TopicRepository(db).get_by_id(topic_id):
        raise HTTPException(status_code=404, detail="Topic not found")
    if topic_id in running_topic_ids:
        return {"topic_id": topic_id, "status": "already_running"}

    running_topic_ids.add(topic_id)
    background_tasks.add_task(_run_topic_in_background, topic_id, limit)
    return {"topic_id": topic_id, "status": "started"}


@app.post("/discovery/run-topics")
async def discovery_run_all_topics(background_tasks: BackgroundTasks, limit_per_topic: int = 50):
    """
    Плановый прогон discovery по ВСЕМ активным топикам в базе.
    Пока вызывается вручную, дальше планируется подключить APScheduler/Celery beat.
    """
    background_tasks.add_task(run_all_active_topics, limit_per_topic)
    return {"status": "started", "message": "Discovery по активным топикам запущен в фоне"}


# ---------------------------------------------------------------------------
# Пользователи
# ---------------------------------------------------------------------------
#
# Регистрация/логин переехали в /auth/* (app/api/auth.py) — там же выдаются
# JWT access/refresh токены. Всё, что относится к КОНКРЕТНОМУ пользователю
# (его подписки, лента), теперь защищено require_self: обладатель валидного
# access-токена может обращаться только к своим собственным user_id — раньше
# любой, кто знал/угадал числовой id, мог читать и менять чужие подписки и
# ленту, потому что общий API_KEY не различал пользователей между собой.


@app.get("/users/{user_id}", response_model=UserResponse)
async def get_user(user_id: int, current_user: User = Depends(require_self), db=Depends(get_db)):
    user = UserRepository(db).get_by_id(user_id)
    if not user:
        raise HTTPException(status_code=404, detail="User not found")
    return user


@app.post("/users/{user_id}/topics/{topic_id}")
async def subscribe_to_topic(
    user_id: int, topic_id: int, current_user: User = Depends(require_self), db=Depends(get_db)
):
    """Подписать текущего пользователя на топик (экран выбора тем при регистрации)"""
    user_repo = UserRepository(db)
    topic_repo = TopicRepository(db)

    if not topic_repo.get_by_id(topic_id):
        raise HTTPException(status_code=404, detail="Topic not found")

    user_repo.subscribe(user_id, topic_id)
    return {"user_id": user_id, "topic_id": topic_id, "subscribed": True}


@app.delete("/users/{user_id}/topics/{topic_id}")
async def unsubscribe_from_topic(
    user_id: int, topic_id: int, current_user: User = Depends(require_self), db=Depends(get_db)
):
    repo = UserRepository(db)
    if not repo.unsubscribe(user_id, topic_id):
        raise HTTPException(status_code=404, detail="Subscription not found")
    return {"user_id": user_id, "topic_id": topic_id, "subscribed": False}


@app.get("/users/{user_id}/topics", response_model=list[TopicResponse])
async def get_user_topics(user_id: int, current_user: User = Depends(require_self), db=Depends(get_db)):
    """Топики, на которые подписан текущий пользователь"""
    repo = UserRepository(db)
    return list(repo.list_topics(user_id))


@app.get("/users/{user_id}/feed")
async def get_user_feed(
    user_id: int, limit_per_topic: int = 20, current_user: User = Depends(require_self), db=Depends(get_db)
):
    """
    Персональная лента текущего пользователя: статьи по всем топикам, на
    которые он подписан, отсортированные по дате.
    """
    user_repo = UserRepository(db)
    topic_repo = TopicRepository(db)

    topics = user_repo.list_topics(user_id)
    feed = []
    for topic in topics:
        articles = topic_repo.get_articles(topic.id, limit=limit_per_topic)
        for a in articles:
            feed.append(
                {
                    "topic_id": topic.id,
                    "topic_label": topic.label,
                    "id": a.id,
                    "title": a.title,
                    "url": a.url,
                    "source": a.source,
                    "published_date": a.published_date,
                    "created_at": a.created_at,
                }
            )

    feed.sort(key=lambda a: a["created_at"], reverse=True)
    return {"user_id": user_id, "topics_count": len(topics), "total": len(feed), "feed": feed}


@app.post("/summarize-news", response_class=PlainTextResponse)
def summarize_news(payload: SummarizeNewsRequest) -> PlainTextResponse:
    if not payload.articles:
        raise HTTPException(status_code=400, detail="articles must not be empty")

    try:
        summary = run_opencode_news_summary(payload)
    except OpenCodeTimeoutError as exc:
        raise HTTPException(status_code=504, detail=str(exc)) from exc
    except OpenCodeInvalidOutputError as exc:
        raise HTTPException(status_code=502, detail="Summarization model returned an invalid response") from exc
    except OpenCodeError as exc:
        raise HTTPException(status_code=502, detail="Summarization service failed") from exc

    return PlainTextResponse(summary, media_type="text/plain; charset=utf-8")


if __name__ == "__main__":
    uvicorn.run(
        "app.api.main:app",
        host="0.0.0.0",
        port=8000,
        reload=False,
    )