import asyncio
import html
import re
from collections.abc import Callable
from datetime import datetime

from app.config.logging import logger
from app.config.settings import settings
from app.core.models import Article
from app.discovery.domains import domain_of
from app.ingestion.downloader import downloader
from app.ingestion.extractor import extract_content
from app.ingestion.hashing import generate_content_hash
from app.ingestion.language import detect_language
from app.processing.keywords import extract_keywords, extract_keywords_batch
from app.processing.ner import extract_entities, extract_entities_batch
from app.storage.postgres import get_db
from app.storage.redis import redis_client
from app.storage.repositories.article_repository import ArticleRepository
from app.storage.repositories.source_quality_repository import SourceQualityRepository
from app.translation import TRANSLATION_BATCH_SIZE, TRANSLATION_CONCURRENCY, translate_articles_to_russian

ProgressCallback = Callable[[str, int, str], None]
ArticleSavedCallback = Callable[[int], None]
AiBatchCallback = Callable[[list[dict]], None]


async def process_articles(
    articles: list[dict],
    progress_callback: ProgressCallback | None = None,
    article_saved_callback: ArticleSavedCallback | None = None,
    enrich_articles: bool = True,
    ai_batch_callback: AiBatchCallback | None = None,
) -> list[dict]:
    """Full ingestion pipeline with duplicate protection"""
    processed: list[dict] = []

    # Дешёвая последовательная предфильтрация (валидация URL + Redis-дедуп) —
    # оставляем как есть, это быстрые локальные/redis-запросы.
    candidates: list[tuple[dict, str]] = []
    for raw in articles:
        url = raw.get("url")
        if not url:
            continue
        if len(url) > 500:
            logger.warning(f"Skipping article with URL longer than 500 chars: {url[:80]}...")
            continue
        if redis_client.is_url_processed(url):
            continue
        candidates.append((raw, url))

    extracted_articles, quality_samples = await _download_and_extract_all(candidates, progress_callback)
    _record_source_quality(quality_samples)

    russian_articles = [article for article in extracted_articles if article["language"] == "ru"]
    for article in russian_articles:
        article["language"] = "ru"

    # Russian articles can be published before the AI call. Their short,
    # deterministic fallback summary makes the feed useful immediately; the
    # unified translation+summary request replaces it a little later.
    await asyncio.to_thread(
        _save_articles,
        russian_articles,
        processed,
        progress_callback,
        article_saved_callback,
        progress_start=46,
        progress_span=2,
        enrich_articles=enrich_articles,
    )

    ai_semaphore = asyncio.Semaphore(TRANSLATION_CONCURRENCY)

    async def process_ai_batch(batch: list[dict]) -> list[dict]:
        async with ai_semaphore:
            try:
                logger.info(f"Translating/summarizing {len(batch)} articles in one OpenCode request")
                return await asyncio.to_thread(translate_articles_to_russian, batch)
            except Exception as exc:
                logger.exception(
                    "Could not translate/summarize article batch; Russian articles keep their "
                    f"fallback summaries and foreign text will not be published: {exc}"
                )
                return []

    ai_batches = [
        extracted_articles[offset : offset + TRANSLATION_BATCH_SIZE]
        for offset in range(0, len(extracted_articles), TRANSLATION_BATCH_SIZE)
    ]
    if ai_batch_callback:
        for batch in ai_batches:
            ai_batch_callback(batch)
        logger.info(
            f"Published {len(russian_articles)} Russian article(s); queued "
            f"{len(extracted_articles)} article(s) for unified AI processing"
        )
        return processed

    if ai_batches:
        _report(
            progress_callback,
            "processing_ai",
            50,
            f"Переводим и готовим краткие содержания: {len(extracted_articles)}",
        )
        completed_batches = 0
        tasks = [asyncio.create_task(process_ai_batch(batch)) for batch in ai_batches]
        for task in asyncio.as_completed(tasks):
            localized_articles = await task
            completed_batches += 1
            if localized_articles:
                russian_updates = [
                    article for article in localized_articles if article.get("original_language") == "ru"
                ]
                foreign_articles = [
                    article for article in localized_articles if article.get("original_language") != "ru"
                ]
                if russian_updates:
                    await asyncio.to_thread(_update_ai_summaries, russian_updates, processed)
                if foreign_articles:
                    await asyncio.to_thread(
                        _save_articles,
                        foreign_articles,
                        processed,
                        progress_callback,
                        article_saved_callback,
                        progress_start=50,
                        progress_span=18,
                        enrich_articles=enrich_articles,
                    )
            _report(
                progress_callback,
                "processing_ai",
                50 + int((completed_batches / len(ai_batches)) * 18),
                f"Готово AI-пакетов: {completed_batches} из {len(ai_batches)}",
            )

    logger.info(f"Ingestion completed. Saved {len(processed)} new articles.")
    return processed


async def _download_and_extract_all(
    candidates: list[tuple[dict, str]],
    progress_callback: ProgressCallback | None,
) -> tuple[list[dict], list[dict]]:
    """
    Скачивает и извлекает текст статей параллельно, не более
    settings.INGESTION_DOWNLOAD_CONCURRENCY одновременно.

    Заодно отбрасывает статьи короче settings.MIN_ARTICLE_TEXT_LENGTH — и
    после extract_content, и после RSS-фолбэка: короткий/пустой текст почти
    всегда означает, что извлечение не удалось.

    Помимо извлечённых статей возвращает сырые сэмплы качества по каждой
    попытке — включая отброшенные (too_short/failed), не только успешные: именно
    отброшенные статьи и есть главный сигнал для SOURCE_DOMAIN_DENYLIST или
    понижения веса source_type.
    """
    if not candidates:
        return [], []

    total = len(candidates)
    semaphore = asyncio.Semaphore(settings.INGESTION_DOWNLOAD_CONCURRENCY)
    completed = 0

    async def fetch_one(raw: dict, url: str) -> tuple[dict | None, dict]:
        nonlocal completed
        async with semaphore:
            download_attempts = 1 if raw.get("summary") or raw.get("description") else 3
            page_html = await asyncio.to_thread(downloader.download, url, max_retries=download_attempts)
            extracted = await asyncio.to_thread(extract_content, page_html, url) if page_html else None
            if not extracted or not extracted.get("text"):
                extracted = _fallback_from_feed(raw, url)

        completed += 1
        _report(
            progress_callback,
            "extracting",
            15 + int((completed / total) * 30),
            f"Загружено и распознано: {completed} из {total}",
        )

        source_type = (extracted.get("source_type") if extracted else None) or raw.get("source_type")
        domain = domain_of(url)

        if not extracted:
            return None, {
                "source_type": source_type,
                "domain": domain,
                "outcome": "failed",
                "text_length": 0,
                "language_unknown": False,
            }

        text_length = len(extracted["text"])
        if text_length < settings.MIN_ARTICLE_TEXT_LENGTH:
            return None, {
                "source_type": source_type,
                "domain": domain,
                "outcome": "too_short",
                "text_length": text_length,
                "language_unknown": False,
            }

        if not extracted.get("source_type") and raw.get("source_type"):
            extracted["source_type"] = raw["source_type"]

        language_sample = f"{extracted.get('title', '')}. {extracted['text']}"
        detected_lang = detect_language(language_sample)
        extracted["original_language"] = detected_lang
        extracted["language"] = detected_lang

        return extracted, {
            "source_type": source_type,
            "domain": domain,
            "outcome": "ok",
            "text_length": text_length,
            "language_unknown": detected_lang in (None, "unknown"),
        }

    results = await asyncio.gather(*(fetch_one(raw, url) for raw, url in candidates))
    extracted_articles = [article for article, _sample in results if article is not None]
    quality_samples = [sample for _article, sample in results]
    return extracted_articles, quality_samples


def _record_source_quality(samples: list[dict]) -> None:
    """
    Сохраняет сэмплы качества этого ingestion-прогона одним bulk-insert'ом.
    Best-effort: сбой записи статистики не должен ронять сам сбор новостей.
    """
    if not samples or not settings.SOURCE_QUALITY_TRACKING_ENABLED:
        return
    try:
        with get_db() as db:
            SourceQualityRepository(db).bulk_record(samples)
    except Exception as exc:
        logger.warning(f"Could not record source quality samples: {exc}")


def _enrich_article(text: str | None, title: str) -> tuple[list[str] | None, list[dict] | None]:
    """
    Обогащение статьи перед сохранением: ключевые слова (KeyBERT), сущности
    (spaCy NER).

    Рубрика на уровне статьи (было: classify_topic/app.processing.topics,
    Article.category) убрана — дублировала app.processing.story_topics
    (тот же приём, почти совпадающая таксономия), но, в отличие от него,
    никогда ни в одном API-ответе не использовалась. Тег на уровне статьи,
    если понадобится, дешевле унаследовать от canonical_topics её Story.

    Один общий флаг ARTICLE_ENRICHMENT_ENABLED — если выключен (или текста
    нет), возвращает (None, None) и статья сохраняется как раньше, без
    обогащения.
    """
    if not settings.ARTICLE_ENRICHMENT_ENABLED or not text:
        return None, None

    keywords = extract_keywords(text, limit=settings.KEYWORDS_PER_ARTICLE) or None
    entities = extract_entities(text, limit=settings.ENTITIES_PER_ARTICLE) or None
    return keywords, entities


def _enrich_articles_batch(texts: list[str | None]) -> tuple[list[list[str] | None], list[list[dict] | None]]:
    """
    Батч-версия _enrich_article для всей пачки статей разом — один вызов
    KeyBERT и один проход spaCy nlp.pipe() вместо N отдельных model-вызовов
    (по одному на статью). Это самый медленный последовательный участок
    discovery-цикла: раньше _save_articles обрабатывала статьи строго по
    одной, и на каждую уходило по отдельному вызову двух моделей.

    Дубликаты (по URL/hash) всё равно отсеются ниже в _save_articles перед
    вставкой — обогащение пары статей, которые в итоге окажутся
    дубликатами, на порядок дешевле, чем N отдельных вызовов модели вместо
    одного батча, поэтому фильтровать их здесь заранее не нужно.
    """
    if not settings.ARTICLE_ENRICHMENT_ENABLED:
        return [None] * len(texts), [None] * len(texts)
    keywords_batch = extract_keywords_batch(texts, limit=settings.KEYWORDS_PER_ARTICLE)
    entities_batch = extract_entities_batch(texts, limit=settings.ENTITIES_PER_ARTICLE)
    return keywords_batch, entities_batch


def _save_articles(
    articles: list[dict],
    processed: list[dict],
    progress_callback: ProgressCallback | None,
    article_saved_callback: ArticleSavedCallback | None,
    progress_start: int,
    progress_span: int,
    enrich_articles: bool = True,
) -> None:
    total = max(len(articles), 1)
    if enrich_articles:
        keywords_batch, entities_batch = _enrich_articles_batch([extracted.get("text") for extracted in articles])
    else:
        keywords_batch = [None] * len(articles)
        entities_batch = [None] * len(articles)

    for position, extracted in enumerate(articles, start=1):
        url = extracted["url"]

        # Hash
        content_hash = generate_content_hash(extracted["text"])

        # Сохранение в БД
        with get_db() as db:
            repo = ArticleRepository(db)

            try:
                # Проверка на существующий URL
                if repo.get_by_url(url):
                    logger.debug(f"URL already exists in DB: {url}")
                    redis_client.cache_url(url)
                    continue

                # Проверка на похожий контент по hash
                if repo.get_by_hash(content_hash):
                    logger.debug(f"Duplicate content by hash: {url}")
                    redis_client.cache_url(url)
                    continue

                title = (extracted.get("title") or "No Title")[:490]
                source = extracted.get("source") or None
                if source:
                    source = source[:190]

                generated_summary = extracted.get("summary") or _build_summary(extracted.get("text"), title)
                summary_generated_by = extracted.get("summary_generated_by") or (
                    "ai" if extracted.get("summary") else "extractive"
                )
                keywords, entities = keywords_batch[position - 1], entities_batch[position - 1]
                db_article = Article(
                    url=extracted["url"],
                    title=title,
                    content=extracted.get("text"),
                    summary=generated_summary,
                    summary_generated_by=summary_generated_by,
                    language="ru",
                    original_language=extracted.get("original_language") or "unknown",
                    authors=extracted.get("authors", []),
                    published_date=_parse_datetime(extracted.get("published_date")),
                    source=source,
                    source_type=extracted.get("source_type"),
                    hash=content_hash,
                    keywords=keywords,
                    entities=entities,
                )

                db.add(db_article)
                repo.commit()
                db.refresh(db_article)

                extracted["id"] = db_article.id
                processed.append(extracted)
                redis_client.cache_url(url)
                if article_saved_callback:
                    try:
                        article_saved_callback(db_article.id)
                    except Exception as exc:
                        logger.warning(f"Article {db_article.id} was saved but could not be published early: {exc}")

                logger.info(f"Saved: {extracted['title'][:70]}...")

            except Exception as e:
                logger.error(f"DB save error for {url}: {e}")
                db.rollback()

        _report(
            progress_callback,
            "saving",
            progress_start + int((position / total) * progress_span),
            f"Сохранено новых статей: {len(processed)}",
        )


def _update_ai_summaries(localized_articles: list[dict], processed: list[dict]) -> None:
    """Replace early fallback summaries without inserting duplicate articles."""
    localized_by_url = {article["url"]: article for article in localized_articles if article.get("url")}
    if not localized_by_url:
        return

    processed_by_url = {article.get("url"): article for article in processed}
    with get_db() as db:
        repo = ArticleRepository(db)
        updated_urls: set[str] = set()
        for url, localized in localized_by_url.items():
            db_article = repo.get_by_url(url)
            if not db_article:
                continue
            db_article.summary = localized.get("summary") or db_article.summary
            db_article.summary_generated_by = "ai"
            localized["id"] = db_article.id
            updated_urls.add(url)
        repo.commit()

    for url in updated_urls:
        localized = localized_by_url[url]
        article = processed_by_url.get(url)
        if article:
            article["summary"] = localized.get("summary")
            article["summary_generated_by"] = "ai"
        else:
            processed.append(localized)


def persist_localized_articles(
    localized_articles: list[dict],
    article_saved_callback: ArticleSavedCallback | None = None,
) -> list[dict]:
    """Persist one completed background AI batch and return affected rows."""
    processed: list[dict] = []
    russian_updates = [article for article in localized_articles if article.get("original_language") == "ru"]
    foreign_articles = [article for article in localized_articles if article.get("original_language") != "ru"]
    if russian_updates:
        _update_ai_summaries(russian_updates, processed)
    if foreign_articles:
        _save_articles(
            foreign_articles,
            processed,
            None,
            article_saved_callback,
            progress_start=0,
            progress_span=0,
            enrich_articles=False,
        )
    return processed


def _report(callback: ProgressCallback | None, phase: str, progress: int, message: str) -> None:
    if callback:
        callback(phase, progress, message)


def _fallback_from_feed(raw: dict, url: str) -> dict | None:
    title = str(raw.get("title") or "").strip()
    summary = str(raw.get("summary") or raw.get("description") or "")
    text = html.unescape(re.sub(r"<[^>]+>", " ", summary))
    text = " ".join(text.split())
    if text.endswith(("...", "…")):
        text = title
    if not text:
        text = title
    if not title or not text:
        return None
    logger.info(f"Using RSS metadata fallback for {url}")
    return {
        "url": url,
        "title": title,
        "text": text,
        "source": raw.get("source"),
        "published_date": raw.get("published_date"),
        "authors": [],
    }


def _build_summary(text: str | None, title: str) -> str:
    normalized = " ".join((text or "").split())
    if not normalized or normalized == title:
        return title
    complete_sentences = re.findall(r"[^.!?]+[.!?]+(?:[\"»)]*)", normalized)
    if not complete_sentences:
        return title
    return " ".join(sentence.strip() for sentence in complete_sentences[:2])


def _parse_datetime(value) -> datetime | None:
    if value is None or isinstance(value, datetime):
        return value
    if not isinstance(value, str):
        return None
    try:
        return datetime.fromisoformat(value.strip().replace("Z", "+00:00")).replace(tzinfo=None)
    except ValueError:
        return None
