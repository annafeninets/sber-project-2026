"""
Единая точка входа в цикл discovery -> ingestion -> embeddings -> Qdrant -> кластеризация.

Используется из трёх мест:
  - CLI (app/main.py, app/run_discovery.py) — фоновый прогон без query
  - API /discovery/search — разовый поиск по запросу пользователя
  - worker/CLI — явный операторский прогон по базе активных топиков
"""

import asyncio
import uuid
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime, timedelta
from typing import Any

from pydantic import HttpUrl, ValidationError

from app.article_summarization import summarize_articles_in_russian
from app.config.logging import logger
from app.config.settings import settings
from app.core.enums import GENERIC_SEARCH_SOURCE_TYPES
from app.core.models import Article as ArticleModel
from app.core.models import Story, StoryUpdate
from app.core.schemas import StoryBase
from app.discovery.clients.service import DiscoveryService
from app.discovery.domains import domain_of
from app.ingestion.pipeline import process_articles
from app.opencode_runner import (
    OpenCodeError,
    OpenCodeTimeoutError,
    run_opencode_news_summary,
)
from app.processing import story_linker
from app.processing.clustering import story_builder
from app.processing.embeddings import embedding_model
from app.processing.story_topics import classify_story_topics
from app.schemas import Article, SummarizeNewsRequest
from app.storage.postgres import get_db
from app.storage.qdrant import qdrant_client
from app.storage.redis import redis_client
from app.storage.repositories.article_repository import ArticleRepository
from app.storage.repositories.canonical_topic_repository import CanonicalTopicRepository
from app.storage.repositories.source_quality_repository import SourceQualityRepository
from app.storage.repositories.story_repository import StoryRepository
from app.storage.repositories.topic_repository import TopicRepository
from app.trigger_engine import check_triggers_for_stories


async def run_discovery_cycle(
    query: str | None = None,
    topic_id: int | None = None,
    limit: int = 80,
    summarize: bool = True,
    max_stories_to_summarize: int = 2,
    progress_callback: Callable[[str, int, str], None] | None = None,
    defer_semantic_processing: bool = False,
    ai_batch_callback: Callable[[list[dict]], None] | None = None,
) -> dict[str, Any]:
    """
    Один полный проход пайплайна. topic_id, если передан, привязывает найденные статьи к топику.

    max_stories_to_summarize ограничивает число историй, которые реально уходят
    в OpenCode за один прогон (каждый вызов — отдельный subprocess до 180 сек).
    Без этого лимита прогон с десятками историй растягивается на часы.
    Саммаризируются самые крупные кластеры (больше статей = вероятнее реальное
    событие, а не случайный синглтон).
    """
    _report(progress_callback, "discovering", 5, "Ищем свежие публикации в источниках")
    discovery = DiscoveryService()
    raw_articles = await discovery.discover(query=query, limit=limit)
    logger.info(
        f"Discovered {len(raw_articles)} raw articles" + (f" for query='{query}'" if query else " (background mode)")
    )

    _report(progress_callback, "extracting", 15, f"Найдено публикаций: {len(raw_articles)}")

    def link_saved_article(article_id: int) -> None:
        if topic_id is None:
            return
        with get_db() as db:
            TopicRepository(db).link_article(topic_id, article_id)

    process_kwargs: dict[str, Any] = {}
    queued_ai_articles = 0

    def queue_ai_batch(batch: list[dict]) -> None:
        nonlocal queued_ai_articles
        if ai_batch_callback is None:
            return
        ai_batch_callback(batch)
        queued_ai_articles += len(batch)

    if progress_callback:
        process_kwargs["progress_callback"] = progress_callback
    if topic_id is not None:
        process_kwargs["article_saved_callback"] = link_saved_article
    if defer_semantic_processing:
        # KeyBERT and BGE-M3 are useful, but on a CPU-only server they can
        # take minutes. The user-facing task publishes translated/summarized
        # articles first; semantic indexing continues in a second Celery job.
        process_kwargs["enrich_articles"] = False
    if ai_batch_callback:
        process_kwargs["ai_batch_callback"] = queue_ai_batch
    processed = await process_articles(raw_articles, **process_kwargs)

    matched_article_ids: set[int] = {article["id"] for article in processed if article.get("id")}
    if topic_id:
        _report(progress_callback, "matching", 69, "Привязываем новости к теме")
        with get_db() as db:
            article_repo = ArticleRepository(db)
            topic_repo = TopicRepository(db)
            for raw_article in raw_articles:
                url = raw_article.get("url")
                existing = article_repo.get_by_url(url) if url else None
                if existing and existing.language == "ru":
                    matched_article_ids.add(existing.id)
            for article_id in matched_article_ids:
                topic_repo.link_article(topic_id, article_id)

    if defer_semantic_processing:
        if topic_id:
            with get_db() as db:
                TopicRepository(db).mark_run(topic_id)
        _report(progress_callback, "complete", 100, "Новые публикации уже в ленте")
        return {
            "query": query,
            "topic_id": topic_id,
            "discovered": len(raw_articles),
            "new_articles": len(processed),
            "matched_articles": len(matched_article_ids),
            "indexed_articles": 0,
            "stories": 0,
            "ai_summaries": sum(1 for article in processed if article.get("summary_generated_by") == "ai"),
            "saved_story_ids": [],
            "article_ids": [article["id"] for article in processed if article.get("id")],
            "pending_ai_articles": queued_ai_articles,
            "semantic_processing": "queued",
            "sample_titles": [a.get("title") for a in processed[:5]],
        }

    ai_summaries = 0
    if topic_id:
        _report(progress_callback, "summarizing_articles", 70, "Обновляем краткие содержания старых публикаций")
        ai_summaries = await asyncio.to_thread(_backfill_ai_summaries, topic_id, 20)

    _report(progress_callback, "indexing", 72, "Строим смысловой индекс")
    indexed_articles = await asyncio.to_thread(_index_articles, processed)
    indexed_ids = {article["id"] for article in indexed_articles if article.get("id")}
    await asyncio.to_thread(_repair_pending_embeddings, indexed_ids)

    _report(progress_callback, "clustering", 84, "Объединяем похожие публикации в сюжеты")
    stories = story_builder.build_stories(indexed_articles) if indexed_articles else []
    saved_story_ids = _persist_stories(stories, topic_id=topic_id, topic_label=query)
    _update_article_importance(saved_story_ids)
    await asyncio.to_thread(_tag_story_topics, saved_story_ids)
    if settings.TRIGGER_ENGINE_ENABLED:
        await asyncio.to_thread(check_triggers_for_stories, saved_story_ids)
    await asyncio.to_thread(_check_source_quality)

    story_ids_to_summarize = list(saved_story_ids)
    if summarize and topic_id:
        with get_db() as db:
            pending_updates = StoryRepository(db).list_updates_without_summary(topic_id, limit=2)
            pending_story_ids = [update.story_id for update in pending_updates]
        story_ids_to_summarize = list(dict.fromkeys([*saved_story_ids, *pending_story_ids]))

    if summarize and story_ids_to_summarize:
        _report(progress_callback, "summarizing_stories", 91, "AI-редактор готовит краткие итоги сюжетов")
        await asyncio.to_thread(_summarize_stories, story_ids_to_summarize, max_stories_to_summarize)

    if topic_id:
        with get_db() as db:
            topic_repo = TopicRepository(db)
            topic_repo.mark_run(topic_id)

    _report(progress_callback, "complete", 100, "Лента обновлена")

    return {
        "query": query,
        "topic_id": topic_id,
        "discovered": len(raw_articles),
        "new_articles": len(processed),
        "matched_articles": len(matched_article_ids),
        "indexed_articles": len(indexed_articles),
        "stories": len(stories),
        "ai_summaries": ai_summaries,
        "saved_story_ids": saved_story_ids,
        "sample_titles": [a.get("title") for a in processed[:5]],
    }


def _report(
    callback: Callable[[str, int, str], None] | None,
    phase: str,
    progress: int,
    message: str,
) -> None:
    if callback:
        callback(phase, max(0, min(progress, 100)), message)


def _index_articles(articles: list[dict[str, Any]]) -> list[dict[str, Any]]:
    if not articles:
        return []
    try:
        embeddings = embedding_model.get_embeddings([article.get("text", "")[:2000] for article in articles])
        batch = [
            {
                "vector": embedding,
                "payload": {
                    "title": article.get("title"),
                    "url": article.get("url"),
                    "source": article.get("source"),
                    "language": article.get("language"),
                    "original_language": article.get("original_language"),
                },
                "article_id": article.get("id"),
            }
            for article, embedding in zip(articles, embeddings, strict=True)
        ]
        point_ids = qdrant_client.add_articles(batch)
        for article, embedding, point_id in zip(articles, embeddings, point_ids, strict=True):
            article["embedding"] = embedding
            if article.get("id"):
                with get_db() as db:
                    ArticleRepository(db).update_embedding(article["id"], point_id)
        logger.info(f"Indexed {len(articles)} articles in one embedding/Qdrant batch")
        return articles
    except Exception as exc:
        logger.exception(f"Failed to index article batch: {exc}")
        return []


def _repair_pending_embeddings(skip_ids: set[int], limit: int = 50) -> None:
    """
    Retry articles left in Postgres after a previous Qdrant/model failure.

    Батчит эмбеддинг и запись в Qdrant так же, как _index_articles — один
    вызов get_embeddings()/add_articles() на всю пачку разом, вместо
    отдельного вызова каждой модели/клиента на статью (было — по одной
    статье за раз, единственное небатченное место рядом с уже
    оптимизированным основным путём индексации).

    В отличие от _index_articles, вся функция работает в одной сессии —
    эта ветка обычно чинит немного статей за раз, отдельная сессия на
    каждый update() ни к чему. Если упадёт сам батч-вызов (эмбеддинг или
    Qdrant), все статьи этого прохода просто попадут в следующий вызов
    _repair_pending_embeddings — retry-семантика не меняется.
    """
    with get_db() as db:
        repo = ArticleRepository(db)
        pending = [article for article in repo.list_without_embedding(limit=limit) if article.id not in skip_ids]
        if not pending:
            return

        try:
            embeddings = embedding_model.get_embeddings([(article.content or "")[:2000] for article in pending])
            batch = [
                {
                    "vector": embedding,
                    "payload": {
                        "title": article.title,
                        "url": article.url,
                        "source": article.source,
                        "language": article.language,
                        "original_language": article.original_language,
                    },
                    "article_id": article.id,
                }
                for article, embedding in zip(pending, embeddings, strict=True)
            ]
            point_ids = qdrant_client.add_articles(batch)
        except Exception as exc:
            logger.warning(f"Could not repair article batch: {exc}")
            return

        for article, point_id in zip(pending, point_ids, strict=True):
            try:
                repo.update_embedding(article.id, point_id)
                logger.info(f"Repaired Qdrant index for article {article.id}")
            except Exception as exc:
                logger.warning(f"Could not persist repaired embedding for article {article.id}: {exc}")


def _persist_stories(
    stories: list[dict[str, Any]], topic_id: int | None = None, topic_label: str | None = None
) -> list[int]:
    """
    Сохраняет кластеры, построенные story_builder'ом, в Postgres (Story + StoryArticle).

    Кластер сравнивается с недавними историями той же темы по косинусной
    близости центроидов. Продолжающееся событие дополняет существующую Story,
    а не создаёт дубликат при каждом ручном запуске.
    """
    if not stories:
        return []

    saved_ids: list[int] = []
    with get_db() as db:
        story_repo = StoryRepository(db)

        # Кандидаты для сопоставления запрашиваются один раз на весь цикл,
        # а не на каждый кластер — updated_after/topic_id одинаковы для всех
        # итераций. Истории, созданные/обновлённые более ранними кластерами
        # этого же цикла, добавляются в этот список вручную ниже (через тот
        # же Python-объект, что мутируют set_centroid/update_centroid) —
        # так последующие кластеры по-прежнему видят их, как и раньше при
        # повторном запросе к БД на каждой итерации.
        candidates: list[Story] | None = None
        if settings.STORY_MATCH_ENABLED:
            candidates = list(
                story_repo.list_recent_with_centroid(
                    updated_after=datetime.utcnow() - timedelta(days=settings.STORY_MATCH_LOOKBACK_DAYS),
                    topic_id=topic_id,
                )
            )

        for story in stories:
            articles = story.get("articles", [])
            if not articles:
                continue

            vectors = [article["embedding"] for article in articles if article.get("embedding")]
            if not vectors:
                continue
            centroid = story_linker.compute_centroid(vectors)
            if centroid is None:
                continue

            db_story = None
            if settings.STORY_MATCH_ENABLED and candidates is not None:
                db_story = story_linker.find_matching_story(
                    candidates,
                    centroid,
                    settings.STORY_MATCH_SIMILARITY_THRESHOLD,
                )
            # Existing installations may only have the original ``centroid``
            # populated. Keep them linkable during the gradual migration.
            if not db_story:
                db_story = story_repo.find_similar(centroid=centroid, topic_id=topic_id)
            existing_count = (db_story.article_count or len(db_story.articles)) if db_story else 0

            if not db_story:
                cluster_id = f"{uuid.uuid4().hex[:16]}"
                db_story = story_repo.create(
                    StoryBase(
                        title=story.get("title", "Untitled Story"),
                        summary=None,
                        topic=topic_label,
                        topic_id=topic_id,
                        centroid=centroid,
                        cluster_id=cluster_id,
                    )
                )

            article_ids = [article["id"] for article in articles if article.get("id")]
            already_linked = story_repo.get_linked_article_ids(db_story.id, article_ids) if article_ids else set()

            linked_article_ids: list[int] = []
            new_vectors: list[list[float]] = []
            for article in articles:
                article_id = article.get("id")
                if article_id and article_id not in already_linked:
                    linked_article_ids.append(article_id)
                    if article.get("embedding"):
                        new_vectors.append(article["embedding"])
            if linked_article_ids:
                story_repo.add_articles_to_story(db_story.id, linked_article_ids)

            if existing_count:
                merged_centroid, total_count = story_linker.merge_centroid(
                    db_story.centroid_embedding or db_story.centroid,
                    existing_count,
                    new_vectors,
                )
                db_story.title = story.get("title", db_story.title)
                story_repo.update_centroid(db_story, merged_centroid, total_count)
            else:
                story_repo.set_centroid(db_story, centroid, len(linked_article_ids))

            if candidates is not None and db_story not in candidates:
                candidates.append(db_story)

            if linked_article_ids:
                # Доливаем в ещё непрочитанный батч, если он есть — иначе
                # при следующем прогоне до чтения пользователем предыдущий
                # непрочитанный батч был бы молча потерян (list_latest_unread_updates
                # показывает только один, самый свежий, батч на Story).
                # Если последний батч уже кем-то прочитан — открываем новый:
                # нельзя задним числом менять то, что уже показано пользователю.
                open_update = story_repo.get_open_update(db_story.id)
                if open_update:
                    story_repo.append_to_update(open_update, linked_article_ids)
                else:
                    story_repo.create_update(db_story.id, linked_article_ids)

            saved_ids.append(db_story.id)

    logger.info(f"Persisted {len(saved_ids)} stories to Postgres")
    return saved_ids


def _tag_story_topics(story_ids: list[int]) -> None:
    """
    Мульти-лейбл разметка Story фиксированным справочником canonical_topics.

    В отличие от _summarize_stories, здесь берётся содержимое всей истории
    целиком (заголовок Story + заголовки до 10 её статей), а не только
    последний батч — тема, которую освещает событие, не должна "теряться"
    из-за того, что предыдущее обновление уже прочитано пользователем.

    Полностью пересчитывает теги при каждом вызове (set_story_topics
    заменяет, не накапливает) — так тег снимается сам, если тема Story
    сместилась по мере поступления новых статей.
    """
    if not story_ids:
        return
    with get_db() as db:
        story_repo = StoryRepository(db)
        topic_repo = CanonicalTopicRepository(db)
        for story_id in story_ids:
            story = story_repo.get_by_id(story_id)
            if not story or not story.articles:
                continue
            sample_parts = [story.title or ""] + [article.title or "" for article in story.articles[:10]]
            sample = ". ".join(part for part in sample_parts if part)[:3000]
            scored = classify_story_topics(sample, title=story.title or "")
            topic_repo.set_story_topics(story_id, scored)


def story_trust_score(articles: list) -> float:
    """
    "Достоверность" карточки Story для AI Feed — доля статей истории,
    подтверждённых не общим веб-поиском (SearchApi/Tavily/Serper/Brave/
    You.com — см. GENERIC_SEARCH_SOURCE_TYPES), а настоящим RSS-фидом или
    news-API. 1.0 — все статьи от независимых редакционных источников,
    0.0 — вообще ни одной (только общий веб-поиск).

    Статьи с source_type=None (сохранены до появления этой колонки)
    исключаются из расчёта, а не трактуются как "плохой" источник — иначе
    старые Story получили бы заниженную достоверность без вины источника.
    """
    known = [article for article in articles if article.source_type]
    if not known:
        return 0.5  # нет данных о source_type - нейтрально, не занижаем и не завышаем
    trusted = sum(1 for article in known if article.source_type not in GENERIC_SEARCH_SOURCE_TYPES)
    return round(trusted / len(known), 2)


def _update_article_importance(story_ids: list[int]) -> None:
    """Score editorial importance from independent coverage inside a story.

    Date remains the primary feed sort key. This score only breaks ties in the
    default feed and powers the explicit "important" sort mode.
    """
    if not story_ids:
        return
    allowlist = settings.source_domain_allowlist_set
    demoted_source_types: set[str] = set(GENERIC_SEARCH_SOURCE_TYPES)
    if settings.SOURCE_QUALITY_AUTO_ACTION_ENABLED:
        demoted_source_types |= redis_client.get_auto_demoted_source_types()
    with get_db() as db:
        repository = StoryRepository(db)
        for story_id in story_ids:
            story = repository.get_by_id(story_id)
            if not story or not story.articles:
                continue
            sources = {article.source.casefold() for article in story.articles if article.source}
            coverage_score = min(len(story.articles), 8) * 0.06
            source_score = min(len(sources), 6) * 0.10
            importance = min(1.0, round(0.12 + coverage_score + source_score, 3))
            known_source_types = [a.source_type for a in story.articles if a.source_type]
            if known_source_types and all(st in demoted_source_types for st in known_source_types):
                importance = min(importance, 0.35)

            # если историю подтвердил хотя бы один домен из SOURCE_DOMAIN_ALLOWLIST —
            # небольшой прямой бонус, независимо от того, какой discovery-источник его нашёл
            if allowlist and any(domain_of(article.url) in allowlist for article in story.articles if article.url):
                importance = min(1.0, round(importance + 0.15, 3))

            for article in story.articles:
                article.importance_score = max(article.importance_score or 0.0, importance)
        db.commit()


def _check_source_quality() -> None:
    """
    Проверяет накопленную (реальную, из production ingestion-прогонов, а не
    ручного tests/test_source_quality.py) статистику качества источников и
    доменов за последние settings.SOURCE_QUALITY_LOOKBACK_DAYS дней и логирует
    WARNING для тех, чей extraction_success_rate ниже
    settings.SOURCE_QUALITY_MIN_SUCCESS_RATE — тот же порог (по умолчанию
    30%) и стиль сообщения, что и "ВНИМАНИЕ: ..." в ручном тесте, чтобы оба
    сигнала читались одинаково.

    Если settings.SOURCE_QUALITY_AUTO_ACTION_ENABLED — вдобавок к логированию
    реально применяет результат: домены уходят во временный auto-denylist
    (Redis, TTL), source_type — во временный auto-demote (тот же эффект, что
    и статический GENERIC_SEARCH_SOURCE_TYPES, только динамический). Раньше почитать WARNING и вручную
    поправить .env; теперь можно включить полную автоматизацию.

    Throttled Redis-локом (SOURCE_QUALITY_CHECK_COOLDOWN_HOURS): вызывается
    из run_discovery_cycle на каждом прогоне, но сама проверка выполняется не
    чаще раза в сутки — иначе каждый обычный прогон discovery заново
    пересчитывал бы и логировал одно и то же о давно известных проблемных
    источниках.
    """
    if not settings.SOURCE_QUALITY_CHECK_ENABLED:
        return
    if not redis_client.try_acquire_quality_check_lock(settings.SOURCE_QUALITY_CHECK_COOLDOWN_HOURS * 3600):
        return

    try:
        with get_db() as db:
            repo = SourceQualityRepository(db)
            domain_stats = repo.list_domain_stats(
                days=settings.SOURCE_QUALITY_LOOKBACK_DAYS,
                min_samples=settings.SOURCE_QUALITY_MIN_SAMPLES,
            )
            source_type_stats = repo.list_source_type_stats(
                days=settings.SOURCE_QUALITY_LOOKBACK_DAYS,
                min_samples=settings.SOURCE_QUALITY_MIN_SAMPLES,
            )
    except Exception as exc:
        logger.warning(f"Could not evaluate source quality stats: {exc}")
        return

    window = settings.SOURCE_QUALITY_LOOKBACK_DAYS
    bad_domains: set[str] = set()
    for stat in domain_stats:
        rate = stat.extraction_success_rate
        if rate is not None and rate < settings.SOURCE_QUALITY_MIN_SUCCESS_RATE:
            logger.warning(
                f"ВНИМАНИЕ: домен {stat.key} — только {rate * 100:.0f}% статей за последние {window} дн. "
                f"дали содержательный текст ({stat.fetched} сэмплов). Кандидат на SOURCE_DOMAIN_DENYLIST."
            )
            bad_domains.add(stat.key)

    bad_source_types: set[str] = set()
    for stat in source_type_stats:
        rate = stat.extraction_success_rate
        if rate is not None and rate < settings.SOURCE_QUALITY_MIN_SUCCESS_RATE:
            logger.warning(
                f"ВНИМАНИЕ: источник {stat.key} — только {rate * 100:.0f}% статей за последние {window} дн. "
                f"дали содержательный текст ({stat.fetched} сэмплов). "
                "Кандидат на понижение веса (GENERIC_SEARCH_SOURCE_TYPES)."
            )
            bad_source_types.add(stat.key)

    if settings.SOURCE_QUALITY_AUTO_ACTION_ENABLED:
        ttl = settings.SOURCE_QUALITY_AUTO_ACTION_TTL_HOURS * 3600
        redis_client.set_auto_denylisted_domains(bad_domains, ttl)
        redis_client.set_auto_demoted_source_types(bad_source_types, ttl)
        if bad_domains or bad_source_types:
            logger.warning(
                f"Автоматически применено временное действие на {settings.SOURCE_QUALITY_AUTO_ACTION_TTL_HOURS}ч: "
                f"denylist +{len(bad_domains)} домен(ов) ({', '.join(sorted(bad_domains)) or '-'}), "
                f"demote +{len(bad_source_types)} source_type(ов) ({', '.join(sorted(bad_source_types)) or '-'})"
            )


def _backfill_ai_summaries(topic_id: int, limit: int) -> int:
    with get_db() as db:
        articles = TopicRepository(db).list_articles_without_ai_summary(topic_id, limit=limit)
        if not articles:
            return 0
        payload = [{"title": article.title, "text": article.content or article.title} for article in articles]
        try:
            summaries = summarize_articles_in_russian(payload)
        except Exception as exc:
            logger.warning(f"Could not backfill AI summaries for topic {topic_id}: {exc}")
            return 0
        for item in summaries:
            article = articles[item["index"]]
            article.summary = item["summary"]
            article.summary_generated_by = "ai"
        db.commit()
        return len(summaries)


def _to_http_url(value: str | None) -> HttpUrl | None:
    """Преобразует строку в HttpUrl или возвращает None."""
    if not value:
        return None
    try:
        return HttpUrl(value)
    except ValidationError:
        return None


def _summarize_stories(story_ids: list[int], max_stories: int = 2, max_articles_per_story: int = 15) -> None:
    """
    Генерирует саммаризацию для сюжетов через OpenCode.

    Саммаризируется не вся накопленная история сюжета, а только его самое свежее
    обновление и только статьи, попавшие именно в этот батч.
    Пользователь, уже прочитавший предыдущий батч этой же Story,
    должен увидеть саммари новых статей, а не пересказ всего, что уже читал.

    Саммаризируются не все story_ids, а только первые max_stories обновлений
    по размеру батча (сортировка по количеству статей, по убыванию).
    """
    if not story_ids:
        return

    requests: list[tuple[int, SummarizeNewsRequest]] = []
    with get_db() as db:
        story_repo = StoryRepository(db)
        updates = [
            update
            for update in (story_repo.get_latest_update(story_id) for story_id in story_ids)
            if update is not None
        ]
        # Обновление с одной статьёй уже покрыто её собственным AI-саммари
        updates = [update for update in updates if not update.summary and len(update.articles) >= 2]
        updates.sort(key=lambda update: len(update.articles), reverse=True)

        for update in updates[:max_stories]:
            article_objects = []
            for article in update.articles[:max_articles_per_story]:
                url = _to_http_url(article.url)
                if not url:
                    continue
                article_objects.append(
                    Article(
                        title=article.title or "Untitled",
                        url=url,
                        source=article.source or "unknown",
                        published_at=article.published_date.isoformat() if article.published_date else None,
                        language=article.language or "en",
                        description=getattr(article, "description", None),
                        text=getattr(article, "content", None),
                    )
                )
            if article_objects:
                requests.append(
                    (update.id, SummarizeNewsRequest(articles=article_objects, target_language="ru", top_k=1))
                )

    if not requests:
        logger.info("No multi-article story updates require an AI summary")
        return

    summaries: dict[int, str] = {}
    with ThreadPoolExecutor(max_workers=min(2, len(requests))) as executor:
        futures = {executor.submit(run_opencode_news_summary, request): update_id for update_id, request in requests}
        for future in as_completed(futures):
            update_id = futures[future]
            try:
                summaries[update_id] = future.result()
            except OpenCodeTimeoutError as exc:
                logger.error(f"Timeout summarizing story update {update_id}: {exc}")
            except OpenCodeError as exc:
                logger.error(f"OpenCode error summarizing story update {update_id}: {exc}")
            except Exception as exc:
                logger.error(f"Unexpected error summarizing story update {update_id}: {exc}")

    with get_db() as db:
        for update_id, summary in summaries.items():
            update = db.get(StoryUpdate, update_id)
            if update:
                update.summary = summary
                logger.info(f"Story update {update_id} (story {update.story_id}) summarized successfully")
        db.commit()

    logger.info("Summarization complete")


async def run_search(query: str, limit: int = 50, owner_id: int | None = None) -> dict[str, Any]:
    """
    Поиск по запросу пользователя. Находит существующий топик с таким же query
    (повторный поиск по той же теме копит статьи в один пул) либо создаёт новый.
    """
    with get_db() as db:
        topic_repo = TopicRepository(db)
        topic = topic_repo.get_or_create(query=query, is_system=False, owner_id=owner_id)
        topic_id = topic.id

    return await run_discovery_cycle(query=query, topic_id=topic_id, limit=limit, summarize=False)


async def run_topic(
    topic_id: int,
    limit: int = 80,
    progress_callback: Callable[[str, int, str], None] | None = None,
    defer_semantic_processing: bool = False,
    ai_batch_callback: Callable[[list[dict]], None] | None = None,
) -> dict[str, Any]:
    """Прогон discovery по конкретному топику из базы (например, по кнопке 'обновить')."""
    with get_db() as db:
        topic_repo = TopicRepository(db)
        topic = topic_repo.get_by_id(topic_id)
        if not topic:
            raise ValueError(f"Topic {topic_id} not found")
        query = topic.query

    return await run_discovery_cycle(
        query=query,
        topic_id=topic_id,
        limit=limit,
        summarize=True,
        progress_callback=progress_callback,
        defer_semantic_processing=defer_semantic_processing,
        ai_batch_callback=ai_batch_callback,
    )


def postprocess_topic_articles(topic_id: int, article_ids: list[int], query: str | None = None) -> dict[str, Any]:
    """Build semantic stories after articles are already visible to users.

    This work is deliberately isolated from the collection job. A slow CPU
    embedding model or unavailable Qdrant can no longer turn a successful
    news download/translation into a red user-facing task.
    """
    unique_ids = list(dict.fromkeys(article_id for article_id in article_ids if article_id))
    if not unique_ids:
        return {"topic_id": topic_id, "indexed_articles": 0, "stories": 0, "saved_story_ids": []}

    with get_db() as db:
        rows = [db.get(ArticleModel, article_id) for article_id in unique_ids]
        articles = [
            {
                "id": article.id,
                "url": article.url,
                "title": article.title,
                "text": article.content or article.summary or article.title,
                "summary": article.summary,
                "source": article.source,
                "source_type": article.source_type,
                "language": article.language,
                "original_language": article.original_language,
                "published_date": article.published_date,
            }
            for article in rows
            if article is not None
        ]

    indexed_articles = _index_articles(articles)
    stories = story_builder.build_stories(indexed_articles) if indexed_articles else []
    saved_story_ids = _persist_stories(stories, topic_id=topic_id, topic_label=query)
    _update_article_importance(saved_story_ids)
    _fill_story_summaries_from_articles(saved_story_ids)
    _tag_story_topics(saved_story_ids)
    if settings.TRIGGER_ENGINE_ENABLED:
        check_triggers_for_stories(saved_story_ids)
    _check_source_quality()
    return {
        "topic_id": topic_id,
        "indexed_articles": len(indexed_articles),
        "stories": len(stories),
        "saved_story_ids": saved_story_ids,
    }


def _fill_story_summaries_from_articles(story_ids: list[int]) -> None:
    """Create immediate story text from the already generated article summaries.

    Article translation and summarization are the only AI prompt in the fast
    collection path. Story cards reuse those trusted summaries instead of
    launching another, slower agent request.
    """
    if not story_ids:
        return
    with get_db() as db:
        repository = StoryRepository(db)
        for story_id in story_ids:
            update = repository.get_latest_update(story_id)
            if not update or update.summary:
                continue
            summaries = [
                " ".join((article.summary or "").split())
                for article in update.articles
                if article.summary and article.summary.strip()
            ]
            if summaries:
                update.summary = " ".join(dict.fromkeys(summaries))[:1400].rstrip()
        db.commit()


async def run_all_active_topics(limit_per_topic: int = 50) -> dict[str, Any]:
    """
    Явный операторский прогон discovery по всем активным топикам в базе.
    Встроенного расписания у проекта нет; функция вызывается только вручную.
    """
    with get_db() as db:
        topic_repo = TopicRepository(db)
        topics = list(topic_repo.list_all(only_active=True))

    results: list[dict[str, Any]] = []
    for topic in topics:
        try:
            result = await run_discovery_cycle(query=topic.query, topic_id=topic.id, limit=limit_per_topic)
            results.append(result)
        except Exception as e:
            logger.error(f"Discovery for topic {topic.id} ({topic.query}) failed: {e}")
            results.append({"topic_id": topic.id, "query": topic.query, "error": str(e)})

    return {"topics_processed": len(topics), "results": results}
