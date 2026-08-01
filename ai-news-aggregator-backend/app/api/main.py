import hmac
from contextlib import asynccontextmanager
from datetime import UTC, datetime

import uvicorn
from fastapi import BackgroundTasks, Depends, FastAPI, HTTPException, Query, Request, Response, status
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse, PlainTextResponse
from pydantic import BaseModel, Field
from sqlalchemy import text
from sqlalchemy.exc import IntegrityError

from app.api.deps import get_current_user, get_db
from app.config.logging import logger
from app.config.settings import settings
from app.core.models import Topic, User
from app.core.schemas import (
    AccessTokenResponse,
    ArticleResponse,
    CollectionJobResponse,
    DigestResponse,
    LoginRequest,
    NewsItemResponse,
    NotificationEngagementStatsResponse,
    NotificationResponse,
    PaginatedNewsResponse,
    PasswordChangeRequest,
    ReadStateResponse,
    RegistrationResponse,
    TopicApiResponse,
    UserActionResponse,
    UserActionUpdateRequest,
    UserApiResponse,
    UserCreate,
    UserTriggerCreateRequest,
    UserTriggerResponse,
)
from app.opencode_runner import (
    OpenCodeError,
    OpenCodeInvalidOutputError,
    OpenCodeTimeoutError,
    run_opencode_news_summary,
)
from app.personalization import compute_interest_score, compute_personalized_score
from app.pipeline import run_search, story_trust_score
from app.processing.embeddings import embedding_model
from app.scheduler import start_scheduler, stop_scheduler
from app.schemas import SummarizeNewsRequest
from app.security import (
    create_access_token,
    hash_password,
    hash_refresh_token,
    new_refresh_token,
    normalize_email,
    verify_password,
)
from app.storage.postgres import engine
from app.storage.qdrant import qdrant_client
from app.storage.redis import redis_client
from app.storage.repositories.article_repository import ArticleRepository
from app.storage.repositories.canonical_topic_repository import CanonicalTopicRepository
from app.storage.repositories.digest_repository import DigestRepository
from app.storage.repositories.notification_repository import NotificationRepository
from app.storage.repositories.story_repository import StoryRepository
from app.storage.repositories.topic_repository import TopicRepository
from app.storage.repositories.user_action_repository import UserActionRepository
from app.storage.repositories.user_repository import UserRepository
from app.storage.repositories.user_trigger_repository import UserTriggerRepository
from app.tasks import task_store
from app.topic_jobs import enqueue_topic, get_job_status


@asynccontextmanager
async def lifespan(_app: FastAPI):
    start_scheduler()
    try:
        yield
    finally:
        stop_scheduler()


app = FastAPI(
    title="AI News Aggregator API",
    version="1.0.0",
    docs_url=None if settings.APP_ENV == "production" else "/docs",
    redoc_url=None if settings.APP_ENV == "production" else "/redoc",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origin_list,
    allow_credentials=bool(settings.cors_origin_list),
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.exception_handler(HTTPException)
async def http_error_handler(_request: Request, exc: HTTPException):
    return JSONResponse(
        status_code=exc.status_code,
        content={"error": {"code": f"http_{exc.status_code}", "message": str(exc.detail)}},
        headers=exc.headers,
    )


@app.exception_handler(RequestValidationError)
async def validation_error_handler(_request: Request, exc: RequestValidationError):
    fields = {".".join(str(part) for part in error["loc"][1:]): error["msg"] for error in exc.errors()}
    return JSONResponse(
        status_code=422,
        content={"error": {"code": "validation_error", "message": "Request validation failed", "fields": fields}},
    )


@app.exception_handler(Exception)
async def unexpected_error_handler(request: Request, exc: Exception):
    logger.exception(f"Unhandled API error for {request.method} {request.url.path}: {exc}")
    return JSONResponse(
        status_code=500,
        content={"error": {"code": "internal_error", "message": "Internal server error"}},
    )


@app.middleware("http")
async def require_api_key(request: Request, call_next):
    public_paths = {"/health", "/health/live", "/docs", "/redoc", "/openapi.json"}
    if settings.API_KEY and request.url.path not in public_paths:
        provided = request.headers.get("X-API-Key", "")
        if not hmac.compare_digest(provided, settings.API_KEY):
            return JSONResponse(
                status_code=401,
                content={"error": {"code": "invalid_api_key", "message": "Invalid or missing API key"}},
            )
    return await call_next(request)


def _set_refresh_cookie(response: Response, token: str) -> None:
    response.set_cookie(
        key="refresh",
        value=token,
        max_age=settings.REFRESH_TOKEN_EXPIRE_DAYS * 86400,
        httponly=True,
        secure=settings.COOKIE_SECURE,
        samesite="lax",
        path="/api/auth",
        domain=settings.COOKIE_DOMAIN or None,
    )


def _clear_refresh_cookie(response: Response) -> None:
    response.delete_cookie(
        key="refresh",
        httponly=True,
        secure=settings.COOKIE_SECURE,
        samesite="lax",
        path="/api/auth",
        domain=settings.COOKIE_DOMAIN or None,
    )


def _user_payload(user: User) -> UserApiResponse:
    return UserApiResponse(id=str(user.id), email=user.email, displayName=user.email.split("@", 1)[0])


def _issue_session(response: Response, user: User, repo: UserRepository) -> AccessTokenResponse:
    access_token, expires_in = create_access_token(user.id)
    refresh_token, refresh_hash, expires_at = new_refresh_token()
    repo.add_refresh_token(refresh_hash, user.id, expires_at)
    _set_refresh_cookie(response, refresh_token)
    return AccessTokenResponse(access_token=access_token, expires_in=expires_in)


@app.post("/auth/register", status_code=status.HTTP_201_CREATED, response_model=RegistrationResponse)
def register(payload: UserCreate, response: Response, db=Depends(get_db)) -> RegistrationResponse:
    repo = UserRepository(db)
    email = normalize_email(payload.email)
    existing = repo.get_by_email(email)
    if existing:
        raise HTTPException(status_code=409, detail="Email is already registered")
    try:
        user = repo.create(email=email, password_hash=hash_password(payload.password))
    except IntegrityError as exc:
        db.rollback()
        raise HTTPException(status_code=409, detail="Email is already registered") from exc
    session = _issue_session(response, user, repo)
    return RegistrationResponse(user=_user_payload(user), **session.model_dump())


@app.post("/auth/login", response_model=AccessTokenResponse)
def login(payload: LoginRequest, response: Response, db=Depends(get_db)) -> AccessTokenResponse:
    repo = UserRepository(db)
    user = repo.get_by_email(normalize_email(payload.email))
    if not user or not verify_password(payload.password, user.password_hash):
        logger.warning(f"Rejected login for email={normalize_email(payload.email)}")
        raise HTTPException(status_code=401, detail="Invalid email or password")
    logger.info(f"Successful login for user_id={user.id}")
    return _issue_session(response, user, repo)


@app.post("/auth/refresh", response_model=AccessTokenResponse)
def refresh_session(request: Request, response: Response, db=Depends(get_db)) -> AccessTokenResponse:
    raw_token = request.cookies.get("refresh")
    if not raw_token:
        raise HTTPException(status_code=401, detail="Refresh token is missing")
    repo = UserRepository(db)
    token = repo.get_refresh_token(hash_refresh_token(raw_token))
    if not token or token.revoked_at or token.expires_at <= datetime.now(UTC).replace(tzinfo=None):
        _clear_refresh_cookie(response)
        raise HTTPException(status_code=401, detail="Refresh token is invalid or expired")
    user = repo.get_by_id(token.user_id)
    if not user:
        _clear_refresh_cookie(response)
        raise HTTPException(status_code=401, detail="User no longer exists")
    repo.revoke_refresh_token(token.token_hash)
    return _issue_session(response, user, repo)


@app.post("/auth/logout", status_code=status.HTTP_204_NO_CONTENT)
def logout(request: Request, response: Response, db=Depends(get_db)) -> Response:
    raw_token = request.cookies.get("refresh")
    if raw_token:
        UserRepository(db).revoke_refresh_token(hash_refresh_token(raw_token))
    _clear_refresh_cookie(response)
    response.status_code = status.HTTP_204_NO_CONTENT
    return response


@app.post("/auth/logout-all", status_code=status.HTTP_204_NO_CONTENT)
def logout_all_sessions(
    response: Response,
    user: User = Depends(get_current_user),
    db=Depends(get_db),
) -> Response:
    UserRepository(db).revoke_all_refresh_tokens(user.id)
    _clear_refresh_cookie(response)
    response.status_code = status.HTTP_204_NO_CONTENT
    return response


@app.get("/auth/me", response_model=UserApiResponse)
def current_user(user: User = Depends(get_current_user)) -> UserApiResponse:
    return _user_payload(user)


@app.put("/auth/password", status_code=status.HTTP_204_NO_CONTENT)
def change_password(
    payload: PasswordChangeRequest,
    user: User = Depends(get_current_user),
    db=Depends(get_db),
) -> Response:
    repository = UserRepository(db)
    repository.set_password(user, hash_password(payload.new_password))
    repository.revoke_all_refresh_tokens(user.id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@app.get("/articles")
def get_articles(
    limit: int = 50,
    source: str | None = None,
    _user: User = Depends(get_current_user),
    db=Depends(get_db),
):
    articles = ArticleRepository(db).get_recent(limit=min(max(limit, 1), 200), source=source, language="ru")
    return {"total": len(articles), "articles": articles}


@app.get("/articles/{article_id}", response_model=ArticleResponse)
def get_article(article_id: int, _user: User = Depends(get_current_user), db=Depends(get_db)):
    article = ArticleRepository(db).get_by_id(article_id)
    if not article or article.language != "ru":
        raise HTTPException(status_code=404, detail="Article not found")
    return article


@app.get("/stories")
def get_stories(
    limit: int = 20,
    topic: int | None = None,
    user: User = Depends(get_current_user),
    db=Depends(get_db),
):
    if topic is not None:
        _get_visible_topic(topic, user, TopicRepository(db))
    story_repo = StoryRepository(db)
    stories = story_repo.list_visible(user.id, topic_id=topic, limit=min(max(limit, 1), 100))
    story_ids = [story.id for story in stories]
    unread_updates = story_repo.list_latest_unread_updates(story_ids, user.id)
    # Batch-фетч на всю пачку историй разом
    topics_by_story = CanonicalTopicRepository(db).get_topics_for_stories(story_ids)
    popularity_by_story = UserActionRepository(db).get_popularity_stats(story_ids)
    # Для итоговой формулы персонализации (compute_personalized_score) —
    # тоже разом на всю ленту, а не по одному запросу на историю.
    subscribed_topic_ids = {t.id for t in UserRepository(db).list_topics(user.id)}
    triggered_topic_ids = UserTriggerRepository(db).list_topic_ids_for_user(user.id)
    topic_affinity = UserActionRepository(db).get_topic_affinity(user.id)

    result = []
    for story in stories:
        update = unread_updates.get(story.id)
        if not update:
            # Либо ещё нет ни одного батча (не должно происходить для
            # видимых историй), либо пользователь уже прочитал последнее
            # обновление и новых статей по этому событию пока не нашлось —
            # в обоих случаях историю не показываем.
            continue
        russian_articles = [article for article in update.articles if article.language == "ru"]
        if not russian_articles:
            continue
        published_at = max(
            (article.published_date or article.created_at for article in russian_articles), default=update.created_at
        )
        source_names = sorted({article.source for article in russian_articles if article.source})
        popularity = popularity_by_story.get(story.id, {"opens": 0, "totalInterestScore": 0})
        trust_score = story_trust_score(russian_articles)
        story_topics = topics_by_story.get(story.id, [])
        personalized_score = compute_personalized_score(
            published_at=published_at,
            trust_score=trust_score,
            story_topic_ids=[t.id for t in story_topics],
            story_topic_id=story.topic_id,
            subscribed_topic_ids=subscribed_topic_ids,
            triggered_topic_ids=triggered_topic_ids,
            topic_affinity=topic_affinity,
        )
        result.append(
            {
                "id": str(story.id),
                "title": story.title,
                "summary": update.summary,
                "topic": story.topic,
                "topicId": str(story.topic_id) if story.topic_id else None,
                "publishedAt": published_at,
                "updatedAt": update.created_at,
                "articleCount": len(russian_articles),
                "sources": source_names,
                "sourceCount": len(source_names),
                "topEntities": _top_entities(russian_articles),
                "topics": [{"slug": t.slug, "name": t.name} for t in story_topics],
                "trustScore": trust_score,
                "popularity": popularity,
                "importanceScore": max((article.importance_score or 0.0 for article in russian_articles), default=0.0),
                "personalizedScore": round(personalized_score, 4),
                "summaryReady": bool(update.summary),
                "articles": [
                    {
                        "id": str(article.id),
                        "title": article.title,
                        "url": article.url,
                        "source": article.source,
                        "publishedAt": article.published_date or article.created_at,
                    }
                    for article in russian_articles
                ],
            }
        )
    # personalizedScore — основной ключ сортировки ленты (см.
    # app.personalization.compute_personalized_score: явные предпочтения +
    # неявный интерес + свежесть + достоверность). publishedAt/importanceScore
    # остаются как разрыв ничьих на случай двух историй с одинаковым счётом.
    result.sort(
        key=lambda item: (item["personalizedScore"], item["publishedAt"], item["importanceScore"]), reverse=True
    )
    return {"total": len(result), "items": result}


@app.get("/stories/{story_id}")
def get_story(story_id: int, user: User = Depends(get_current_user), db=Depends(get_db)):
    story_repo = StoryRepository(db)
    story = story_repo.get_visible_by_id(story_id, user.id)
    if not story:
        raise HTTPException(status_code=404, detail="Story not found")
    unread_updates = story_repo.list_latest_unread_updates([story.id], user.id)
    update = unread_updates.get(story.id)
    if not update:
        # Уже прочитано и новых статей по этому событию ещё не нашлось — с
        # точки зрения пользователя это то же самое, что истории не
        # существует прямо сейчас.
        raise HTTPException(status_code=404, detail="Story not found")
    russian_articles = [article for article in update.articles if article.language == "ru"]
    if not russian_articles:
        raise HTTPException(status_code=404, detail="Story not found")
    topic = TopicRepository(db).get_by_id(story.topic_id) if story.topic_id else None
    read_ids = UserRepository(db).read_article_ids(user.id, [article.id for article in russian_articles])
    published_at = max(
        (article.published_date or article.created_at for article in russian_articles), default=update.created_at
    )
    source_names = sorted({article.source for article in russian_articles if article.source})
    # Те же 4 поля обогащения карточки
    canonical_topics = CanonicalTopicRepository(db).get_topics_for_stories([story.id]).get(story.id, [])
    popularity = (
        UserActionRepository(db).get_popularity_stats([story.id]).get(story.id, {"opens": 0, "totalInterestScore": 0})
    )
    return {
        "id": str(story.id),
        "title": story.title,
        "summary": update.summary,
        "summaryReady": bool(update.summary),
        "topicId": str(story.topic_id) if story.topic_id else None,
        "topic": {"id": str(topic.id), "name": topic.label or topic.query, "slug": str(topic.id)} if topic else None,
        "publishedAt": published_at,
        "updatedAt": update.created_at,
        "articleCount": len(russian_articles),
        "sources": source_names,
        "sourceCount": len(source_names),
        "topEntities": _top_entities(russian_articles),
        "topics": [{"slug": t.slug, "name": t.name} for t in canonical_topics],
        "trustScore": story_trust_score(russian_articles),
        "popularity": popularity,
        "importanceScore": max((article.importance_score or 0.0 for article in russian_articles), default=0.0),
        "articles": [
            _article_payload(article, topic, article.id in read_ids)
            for article in sorted(
                russian_articles,
                key=lambda item: (item.published_date or item.created_at, item.importance_score or 0.0),
                reverse=True,
            )
            if topic
        ],
    }


@app.post("/stories/{story_id}/read", response_model=ReadStateResponse)
def mark_story_read(story_id: int, user: User = Depends(get_current_user), db=Depends(get_db)) -> dict:
    """
    Отмечает последнее обновление сюжета прочитанным для этого
    пользователя — каскадно закрывает и все более ранние обновления той же
    Story. Событие остаётся в базе; из ленты пользователя оно пропадёт, пока
    не появится новый батч статей.

    Открытие GET /stories/{id} не отмечает историю прочитанной автоматически:
    фронтенд должен вызывать этот эндпоинт только когда пользователь
    действительно долистал материал до конца, а не просто открыл страницу.
    """
    story_repo = StoryRepository(db)
    story = story_repo.get_visible_by_id(story_id, user.id)
    if not story:
        raise HTTPException(status_code=404, detail="Story not found")
    story_repo.mark_all_updates_read(user.id, story.id)
    return {"read": True}


def _user_action_response(story_id: int, action) -> UserActionResponse:
    return UserActionResponse(
        storyId=str(story_id),
        opened=action.opened,
        readTimeSeconds=action.read_time_seconds,
        scrollDepth=action.scroll_depth,
        liked=action.liked,
        disliked=action.disliked,
        bookmarked=action.bookmarked,
        shared=action.shared,
        openedSource=action.opened_source,
        interestScore=round(compute_interest_score(action), 3),
    )


@app.get("/stories/{story_id}/actions", response_model=UserActionResponse)
def get_story_action(story_id: int, user: User = Depends(get_current_user), db=Depends(get_db)) -> UserActionResponse:
    """Текущее состояние вовлечённости пользователя в историю + посчитанный Interest Score."""
    if not StoryRepository(db).get_visible_by_id(story_id, user.id):
        raise HTTPException(status_code=404, detail="Story not found")
    action = UserActionRepository(db).get_or_create(user.id, story_id)
    return _user_action_response(story_id, action)


@app.post("/stories/{story_id}/actions", response_model=UserActionResponse)
def update_story_action(
    story_id: int,
    payload: UserActionUpdateRequest,
    user: User = Depends(get_current_user),
    db=Depends(get_db),
) -> UserActionResponse:
    """
    Частичное обновление вовлечённости пользователя в историю — основа
    Interest Score для персонализации. Присылать нужно
    только изменившиеся поля; read_time_seconds/scroll_depth обычно
    отправляются вместе на unmount страницы истории.
    """
    if not StoryRepository(db).get_visible_by_id(story_id, user.id):
        raise HTTPException(status_code=404, detail="Story not found")

    repo = UserActionRepository(db)
    action = repo.get_or_create(user.id, story_id)

    if payload.opened is True:
        action = repo.record_open(user.id, story_id)
    if payload.read_time_seconds is not None or payload.scroll_depth is not None:
        action = repo.record_progress(
            user.id,
            story_id,
            read_time_seconds=payload.read_time_seconds if payload.read_time_seconds is not None else 0,
            scroll_depth=payload.scroll_depth if payload.scroll_depth is not None else 0.0,
        )
    if payload.liked is not None:
        action = repo.set_liked(user.id, story_id, payload.liked)
    if payload.disliked is not None:
        action = repo.set_disliked(user.id, story_id, payload.disliked)
    if payload.bookmarked is not None:
        action = repo.set_bookmarked(user.id, story_id, payload.bookmarked)
    if payload.shared is not None:
        action = repo.set_shared(user.id, story_id, payload.shared)
    if payload.opened_source is not None:
        action = repo.set_opened_source(user.id, story_id, payload.opened_source)

    return _user_action_response(story_id, action)


@app.get("/search")
def semantic_search(
    query: str,
    limit: int = 10,
    score_threshold: float = 0.3,
    _user: User = Depends(get_current_user),
    db=Depends(get_db),
):
    if not query.strip():
        raise HTTPException(status_code=400, detail="query must not be empty")
    hits = qdrant_client.search_similar(
        query_vector=embedding_model.get_embedding(query), limit=min(max(limit, 1), 50), score_threshold=score_threshold
    )
    repo = ArticleRepository(db)
    article_ids = [hit.get("payload", {}).get("article_id") for hit in hits]
    article_ids = [article_id for article_id in article_ids if article_id]
    articles_by_id = repo.get_by_ids(article_ids)

    results = []
    for hit in hits:
        payload = hit.get("payload", {}) or {}
        article_id = payload.get("article_id")
        article = articles_by_id.get(article_id) if article_id else None
        if not article or article.language != "ru":
            continue
        results.append(
            {
                "score": hit.get("score"),
                "article_id": article.id,
                "title": article.title,
                "url": article.url,
                "source": article.source,
                "language": article.language,
                "original_language": article.original_language,
                "content_preview": article.content[:500] if article.content else None,
                "published_date": article.published_date,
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
    healthy = all(value == "ok" for value in checks.values())
    return JSONResponse(
        status_code=200 if healthy else 503,
        content={"status": "healthy" if healthy else "unhealthy", "services": checks},
    )


class SearchRequest(BaseModel):
    query: str = Field(min_length=1, max_length=500)
    limit: int = Field(default=50, ge=1, le=200)


class TopicCreateRequest(BaseModel):
    name: str = Field(min_length=2, max_length=40)


def _topic_payload(topic: Topic, subscribed_ids: set[int]) -> dict:
    return {
        "id": str(topic.id),
        "name": topic.label or topic.query,
        "slug": str(topic.id),
        "kind": "fixed" if topic.is_system else "user",
        "subscribed": topic.id in subscribed_ids,
        "ownerId": str(topic.owner_id) if topic.owner_id else None,
        "lastRunAt": topic.last_run_at,
    }


def _get_visible_topic(topic_id: int, user: User, repo: TopicRepository) -> Topic:
    topic = repo.get_by_id(topic_id)
    if not topic or (not topic.is_system and topic.owner_id != user.id):
        raise HTTPException(status_code=404, detail="Topic not found")
    return topic


def _top_entities(articles: list, limit: int = 5) -> list[dict]:
    """
    "Главные сущности" карточки Story для AI Feed — агрегирует
    Article.entities по всем статьям
    истории, считает по (text, type) — "OpenAI"/ORG и "OpenAI"/MISC не
    схлопываются в одну, — и берёт топ по числу статей, в которых сущность
    встретилась (не по числу упоминаний внутри одной статьи).
    """
    counts: dict[tuple[str, str], int] = {}
    for article in articles:
        seen_in_this_article = set()
        for entity in article.entities or []:
            key = (entity.get("text"), entity.get("type"))
            if not key[0] or key in seen_in_this_article:
                continue
            seen_in_this_article.add(key)
            counts[key] = counts.get(key, 0) + 1
    ranked = sorted(counts.items(), key=lambda item: item[1], reverse=True)
    return [{"text": text, "type": entity_type} for (text, entity_type), _count in ranked[:limit]]


@app.post("/discovery/search", status_code=status.HTTP_202_ACCEPTED)
async def discovery_search(
    payload: SearchRequest,
    background_tasks: BackgroundTasks,
    user: User = Depends(get_current_user),
) -> dict[str, str]:
    task_id = task_store.create()
    background_tasks.add_task(
        _run_discovery_search_task,
        task_id,
        payload.query,
        payload.limit,
        user.id,
    )
    return {"taskId": task_id, "status": "pending"}


async def _run_discovery_search_task(
    task_id: str,
    query: str,
    limit: int,
    owner_id: int,
) -> None:
    task_store.set_running(task_id)
    try:
        result = await run_search(query=query, limit=limit, owner_id=owner_id)
        task_store.set_done(task_id, result)
    except Exception as exc:
        logger.exception(f"Discovery search task {task_id} failed: {exc}")
        task_store.set_failed(task_id, exc)


@app.get("/discovery/search/{task_id}")
def discovery_search_status(task_id: str, _user: User = Depends(get_current_user)) -> dict:
    task = task_store.get(task_id)
    if not task:
        raise HTTPException(status_code=404, detail="Discovery task not found")
    return task


@app.get("/topics", response_model=list[TopicApiResponse])
def list_topics(user: User = Depends(get_current_user), db=Depends(get_db)) -> list[dict]:
    topic_repo = TopicRepository(db)
    subscribed_ids = {topic.id for topic in UserRepository(db).list_topics(user.id)}
    return [_topic_payload(topic, subscribed_ids) for topic in topic_repo.list_visible(user.id)]


@app.post("/topics", status_code=status.HTTP_201_CREATED, response_model=TopicApiResponse)
def create_topic(payload: TopicCreateRequest, user: User = Depends(get_current_user), db=Depends(get_db)) -> dict:
    repo = TopicRepository(db)
    if repo.get_by_query(payload.name, owner_id=user.id):
        raise HTTPException(status_code=409, detail="You already have a topic with this name")
    try:
        topic = repo.get_or_create(query=payload.name, label=payload.name, owner_id=user.id)
    except IntegrityError as exc:
        db.rollback()
        raise HTTPException(status_code=409, detail="You already have a topic with this name") from exc
    UserRepository(db).subscribe(user.id, topic.id)
    return _topic_payload(topic, {topic.id})


@app.delete("/topics/{topic_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_topic(topic_id: int, user: User = Depends(get_current_user), db=Depends(get_db)) -> Response:
    topic = TopicRepository(db).get_by_id(topic_id)
    if not topic:
        raise HTTPException(status_code=404, detail="Topic not found")
    if topic.is_system or topic.owner_id != user.id:
        raise HTTPException(status_code=403, detail="Only the owner can delete a custom topic")
    TopicRepository(db).delete(topic_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@app.post("/topics/{topic_id}/subscribe")
def subscribe(topic_id: int, user: User = Depends(get_current_user), db=Depends(get_db)) -> dict:
    _get_visible_topic(topic_id, user, TopicRepository(db))
    UserRepository(db).subscribe(user.id, topic_id)
    return {"subscribed": True}


@app.delete("/topics/{topic_id}/subscribe")
def unsubscribe(topic_id: int, user: User = Depends(get_current_user), db=Depends(get_db)) -> dict:
    _get_visible_topic(topic_id, user, TopicRepository(db))
    UserRepository(db).unsubscribe(user.id, topic_id)
    return {"subscribed": False}


@app.post(
    "/topics/{topic_id}/run",
    status_code=status.HTTP_202_ACCEPTED,
    response_model=CollectionJobResponse,
)
def run_topic_now(
    topic_id: int,
    limit: int = Query(default=20, ge=1, le=100),
    user: User = Depends(get_current_user),
    db=Depends(get_db),
) -> dict:
    _get_visible_topic(topic_id, user, TopicRepository(db))
    task_id, job_status = enqueue_topic(topic_id, limit)
    return {"topicId": str(topic_id), "taskId": task_id, "status": job_status}


@app.get("/jobs/{task_id}")
def job_status(task_id: str, _user: User = Depends(get_current_user)) -> dict:
    return get_job_status(task_id)


@app.get("/topics/{topic_id}/sources")
def topic_sources(topic_id: int, user: User = Depends(get_current_user), db=Depends(get_db)) -> dict:
    repository = TopicRepository(db)
    _get_visible_topic(topic_id, user, repository)
    return {"items": repository.list_sources(topic_id)}


def _article_payload(article, topic: Topic, read: bool, include_body: bool = False) -> dict:
    content = article.content or article.summary or article.title
    paragraphs = [line.strip() for line in content.splitlines() if line.strip()]
    payload = {
        "id": str(article.id),
        "topicId": str(topic.id),
        "topic": {"id": str(topic.id), "name": topic.label or topic.query, "slug": str(topic.id)},
        "title": article.title,
        "summary": article.summary or article.title,
        "coverUrl": None,
        "sourceUrl": article.url,
        "publishedAt": article.published_date or article.created_at,
        "source": article.source,
        "read": read,
        "importanceScore": round(getattr(article, "importance_score", 0.0) or 0.0, 3),
        "summaryGeneratedBy": getattr(article, "summary_generated_by", None) or "extractive",
        "originalLanguage": getattr(article, "original_language", None),
        "translated": bool(
            getattr(article, "original_language", None) and getattr(article, "original_language", None) != "ru"
        ),
    }
    if include_body:
        payload["body"] = paragraphs or [article.title]
    return payload


@app.get("/news", response_model=PaginatedNewsResponse)
def list_news(
    topic_id: int = Query(alias="topic"),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, alias="pageSize", ge=1, le=50),
    query: str | None = Query(default=None, alias="q", max_length=200),
    source: str | None = Query(default=None, max_length=200),
    published_from: datetime | None = Query(default=None, alias="dateFrom"),
    published_to: datetime | None = Query(default=None, alias="dateTo"),
    sort: str = Query(default="newest", pattern="^(newest|important)$"),
    important_only: bool = Query(default=False, alias="importantOnly"),
    user: User = Depends(get_current_user),
    db=Depends(get_db),
) -> dict:
    topic_repo = TopicRepository(db)
    topic = _get_visible_topic(topic_id, user, topic_repo)
    articles, total = topic_repo.get_articles_page(
        topic_id,
        offset=(page - 1) * page_size,
        limit=page_size,
        query=query,
        source=source,
        published_from=published_from,
        published_to=published_to,
        sort=sort,
        important_only=important_only,
    )
    user_repo = UserRepository(db)
    read_ids = user_repo.read_article_ids(user.id, [article.id for article in articles])
    return {
        "items": [_article_payload(article, topic, article.id in read_ids) for article in articles],
        "page": page,
        "pageSize": page_size,
        "total": total,
        "hasMore": page * page_size < total,
    }


def _article_and_topic(article_id: int, user: User, db):
    article = ArticleRepository(db).get_by_id(article_id)
    if not article or article.language != "ru":
        raise HTTPException(status_code=404, detail="News item not found")
    visible_topic = next(
        (topic for topic in article.topics if topic.is_system or topic.owner_id == user.id),
        None,
    )
    if not visible_topic:
        raise HTTPException(status_code=404, detail="News item not found")
    return article, visible_topic


@app.get("/news/{article_id}", response_model=NewsItemResponse)
def news_detail(article_id: int, user: User = Depends(get_current_user), db=Depends(get_db)) -> dict:
    article, topic = _article_and_topic(article_id, user, db)
    is_read = article.id in UserRepository(db).read_article_ids(user.id, [article.id])
    return _article_payload(article, topic, is_read, include_body=True)


@app.post("/news/{article_id}/read", response_model=ReadStateResponse)
def mark_news_read(article_id: int, user: User = Depends(get_current_user), db=Depends(get_db)) -> dict:
    _article_and_topic(article_id, user, db)
    UserRepository(db).mark_read(user.id, article_id)
    return {"read": True}


@app.delete("/news/{article_id}/read", response_model=ReadStateResponse)
def unmark_news_read(article_id: int, user: User = Depends(get_current_user), db=Depends(get_db)) -> dict:
    _article_and_topic(article_id, user, db)
    UserRepository(db).unmark_read(user.id, article_id)
    return {"read": False}


@app.post("/summarize-news", response_class=PlainTextResponse)
def summarize_news(payload: SummarizeNewsRequest, _user: User = Depends(get_current_user)) -> PlainTextResponse:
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


@app.post("/triggers", response_model=UserTriggerResponse, status_code=status.HTTP_201_CREATED)
def create_trigger(
    payload: UserTriggerCreateRequest, user: User = Depends(get_current_user), db=Depends(get_db)
) -> dict:
    """ "Следить за: OpenAI/NVIDIA" — topic_id тот же, что и у /topics (свой custom или системный)."""
    topic = _get_visible_topic(payload.topic_id, user, TopicRepository(db))
    trigger = UserTriggerRepository(db).create(user.id, topic.id)
    return {
        "id": str(trigger.id),
        "topicId": str(trigger.topic_id),
        "topicLabel": topic.label or topic.query,
        "createdAt": trigger.created_at,
    }


@app.get("/triggers", response_model=list[UserTriggerResponse])
def list_triggers(user: User = Depends(get_current_user), db=Depends(get_db)) -> list[dict]:
    triggers = UserTriggerRepository(db).list_for_user(user.id)
    topic_repo = TopicRepository(db)
    # Триггеров у пользователя по определению немного (осознанно заводимая
    # подписка на уведомления, не массовая лента) — по одному topic на
    # триггер, без отдельного batch-метода, не N+1-проблема на практике.
    result = []
    for trigger in triggers:
        topic = topic_repo.get_by_id(trigger.topic_id)
        result.append(
            {
                "id": str(trigger.id),
                "topicId": str(trigger.topic_id),
                "topicLabel": (topic.label or topic.query) if topic else "—",
                "createdAt": trigger.created_at,
            }
        )
    return result


@app.delete("/triggers/{trigger_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_trigger(trigger_id: int, user: User = Depends(get_current_user), db=Depends(get_db)) -> None:
    if not UserTriggerRepository(db).delete(trigger_id, user.id):
        raise HTTPException(status_code=404, detail="Trigger not found")


@app.get("/notifications", response_model=list[NotificationResponse])
def list_notifications(
    unread_only: bool = False, limit: int = 50, user: User = Depends(get_current_user), db=Depends(get_db)
) -> list[dict]:
    notifications = NotificationRepository(db).list_for_user(user.id, unread_only=unread_only, limit=limit)
    return [
        {
            "id": str(n.id),
            "storyId": str(n.story_id),
            "message": n.message,
            "read": n.read_at is not None,
            "clicked": n.clicked_at is not None,
            "createdAt": n.created_at,
        }
        for n in notifications
    ]


@app.post("/notifications/{notification_id}/read", response_model=NotificationResponse)
def mark_notification_read(notification_id: int, user: User = Depends(get_current_user), db=Depends(get_db)) -> dict:
    notification = NotificationRepository(db).mark_read(notification_id, user.id)
    if not notification:
        raise HTTPException(status_code=404, detail="Notification not found")
    return {
        "id": str(notification.id),
        "storyId": str(notification.story_id),
        "message": notification.message,
        "read": notification.read_at is not None,
        "clicked": notification.clicked_at is not None,
        "createdAt": notification.created_at,
    }


@app.post("/notifications/{notification_id}/click", response_model=NotificationResponse)
def mark_notification_clicked(notification_id: int, user: User = Depends(get_current_user), db=Depends(get_db)) -> dict:
    """
    Пользователь перешёл по уведомлению к Story — вызывать в момент
    навигации из UI уведомлений на карточку Story, отдельно от
    /notifications/{id}/read (который означает лишь "отметил как
    прочитанное" в самом списке). Без этого сигнала нечем измерить,
    работает ли Trigger Engine — см. GET /notifications/stats.
    """
    notification = NotificationRepository(db).mark_clicked(notification_id, user.id)
    if not notification:
        raise HTTPException(status_code=404, detail="Notification not found")
    return {
        "id": str(notification.id),
        "storyId": str(notification.story_id),
        "message": notification.message,
        "read": notification.read_at is not None,
        "clicked": notification.clicked_at is not None,
        "createdAt": notification.created_at,
    }


@app.get("/notifications/stats", response_model=NotificationEngagementStatsResponse)
def get_notification_engagement_stats(_user: User = Depends(get_current_user), db=Depends(get_db)) -> dict:
    """
    Глобальная (по всем пользователям, не только текущему) сводка
    вовлечённости в уведомления Trigger Engine — click_rate и доля
    кликов, реально приведших к прочтению Story. См.
    NotificationRepository.get_engagement_stats.
    """
    stats = NotificationRepository(db).get_engagement_stats()
    return {
        "total": stats["total"],
        "clicked": stats["clicked"],
        "clickRate": stats["click_rate"],
        "clickedAndOpenedStory": stats["clicked_and_opened_story"],
    }


@app.get("/digests/{digest_type}/latest", response_model=DigestResponse)
def get_latest_digest(digest_type: str, _user: User = Depends(get_current_user), db=Depends(get_db)) -> dict:
    """
    Последний собранный Digest Generator'ом дайджест данного типа
    (morning/evening/ai_weekly/politics_daily/economy_daily — см.
    app.digest_generator.DIGEST_CONFIGS). Заголовок/summary Story берутся
    актуальные на момент запроса, а не замороженный снимок на момент сборки.
    """
    repo = DigestRepository(db)
    digest = repo.get_latest(digest_type)
    if not digest:
        raise HTTPException(status_code=404, detail=f"No digest generated yet for type {digest_type!r}")
    stories = repo.stories_for_digest(digest)
    # Story.summary — легаси-поле, ничего его больше не пишет (см.
    # app.core.models.Story): актуальный саммари живёт на StoryUpdate,
    # достаём его отдельно на каждую историю (дайджест — максимум
    # DIGEST_MAX_STORIES штук, N+1 здесь не проблема на практике).
    story_repo = StoryRepository(db)
    return {
        "id": str(digest.id),
        "digestType": digest.digest_type,
        "title": digest.title,
        "periodStart": digest.period_start,
        "periodEnd": digest.period_end,
        "createdAt": digest.created_at,
        "stories": [
            {
                "id": str(story.id),
                "title": story.title,
                "summary": (update.summary if (update := story_repo.get_latest_update(story.id)) else None),
            }
            for story in stories
        ],
    }


if __name__ == "__main__":
    uvicorn.run("app.api.main:app", host="0.0.0.0", port=8000, reload=False)
