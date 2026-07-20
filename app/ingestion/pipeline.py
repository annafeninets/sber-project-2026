import asyncio
import html
import re
from collections.abc import Callable
from datetime import datetime

from app.config.logging import logger
from app.config.settings import settings
from app.core.models import Article
from app.ingestion.downloader import downloader
from app.ingestion.extractor import extract_content
from app.ingestion.hashing import generate_content_hash
from app.ingestion.language import detect_language
from app.storage.postgres import get_db
from app.storage.redis import redis_client
from app.storage.repositories.article_repository import ArticleRepository
from app.translation import TRANSLATION_BATCH_SIZE, TRANSLATION_CONCURRENCY, translate_articles_to_russian

ProgressCallback = Callable[[str, int, str], None]
ArticleSavedCallback = Callable[[int], None]


async def process_articles(
    articles: list[dict],
    progress_callback: ProgressCallback | None = None,
    article_saved_callback: ArticleSavedCallback | None = None,
) -> list[dict]:
    """Full ingestion pipeline with duplicate protection"""
    processed: list[dict] = []

    # Дешёвая последовательная предфильтрация (валидация URL + Redis-дедуп) —
    # оставляем как есть, это быстрые локальные/redis-запросы, а не сетевые
    # скачивания страниц, распараллеливать их незачем.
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

    extracted_articles = await _download_and_extract_all(candidates, progress_callback)

    russian_articles = [article for article in extracted_articles if article["language"] == "ru"]
    foreign_articles = [article for article in extracted_articles if article["language"] != "ru"]
    for article in russian_articles:
        article["language"] = "ru"

    # Publish Russian articles immediately. AI summaries are added later by the
    # enrichment phase, so users do not wait for every model call before seeing news.
    _save_articles(
        russian_articles,
        processed,
        progress_callback,
        article_saved_callback,
        progress_start=46,
        progress_span=1,
    )

    translation_semaphore = asyncio.Semaphore(TRANSLATION_CONCURRENCY)

    async def translate_batch(batch: list[dict]) -> list[dict]:
        async with translation_semaphore:
            try:
                logger.info(f"Translating {len(batch)} articles to Russian via OpenCode")
                return await asyncio.to_thread(translate_articles_to_russian, batch)
            except Exception as exc:
                logger.exception(f"Could not translate article batch; foreign text will not be published: {exc}")
                return []

    translation_batches = [
        foreign_articles[offset : offset + TRANSLATION_BATCH_SIZE]
        for offset in range(0, len(foreign_articles), TRANSLATION_BATCH_SIZE)
    ]
    if translation_batches:
        _report(progress_callback, "translating", 50, f"Переводим статей: {len(foreign_articles)}")
        translated_batches = await asyncio.gather(*(translate_batch(batch) for batch in translation_batches))
        translated_articles = []
        for translated_batch in translated_batches:
            translated_articles.extend(translated_batch)
        for article in translated_articles:
            article["language"] = "ru"
        _save_articles(
            translated_articles,
            processed,
            progress_callback,
            article_saved_callback,
            progress_start=52,
            progress_span=16,
        )

    logger.info(f"Ingestion completed. Saved {len(processed)} new articles.")
    return processed


async def _download_and_extract_all(
    candidates: list[tuple[dict, str]],
    progress_callback: ProgressCallback | None,
) -> list[dict]:
    """
    Скачивает и извлекает текст статей параллельно, не более
    settings.INGESTION_DOWNLOAD_CONCURRENCY одновременно.

    Заодно отбрасывает статьи короче settings.MIN_ARTICLE_TEXT_LENGTH — и
    после extract_content, и после RSS-фолбэка: короткий/пустой текст почти
    всегда означает, что извлечение не удалось.
    """
    if not candidates:
        return []

    total = len(candidates)
    semaphore = asyncio.Semaphore(settings.INGESTION_DOWNLOAD_CONCURRENCY)
    completed = 0

    async def fetch_one(raw: dict, url: str) -> dict | None:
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

        if not extracted or len(extracted["text"]) < settings.MIN_ARTICLE_TEXT_LENGTH:
            return None

        if not extracted.get("source_type") and raw.get("source_type"):
            extracted["source_type"] = raw["source_type"]

        language_sample = f"{extracted.get('title', '')}. {extracted['text']}"
        detected_lang = detect_language(language_sample)
        extracted["original_language"] = detected_lang
        extracted["language"] = detected_lang
        return extracted

    results = await asyncio.gather(*(fetch_one(raw, url) for raw, url in candidates))
    return [article for article in results if article is not None]


def _save_articles(
    articles: list[dict],
    processed: list[dict],
    progress_callback: ProgressCallback | None,
    article_saved_callback: ArticleSavedCallback | None,
    progress_start: int,
    progress_span: int,
) -> None:
    total = max(len(articles), 1)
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

                logger.info(f"✓ Saved: {extracted['title'][:70]}...")

            except Exception as e:
                logger.error(f"DB save error for {url}: {e}")
                db.rollback()

        _report(
            progress_callback,
            "saving",
            progress_start + int((position / total) * progress_span),
            f"Сохранено новых статей: {len(processed)}",
        )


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