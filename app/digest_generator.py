"""
Digest Generator — PoC-версия внутри Personalization (в проде вынести в
отдельный сервис). Каждый дайджест — это:

    берёт лучшие Story за окно времени
        ↓
    без дополнительной обработки (никакого LLM-вызова)
        ↓
    кладёт в БД (Digest.story_ids)

"Лучшие" = топ по importance_score среди русскоязычных статей, тот же
сигнал, что уже используется в карточке /stories — см.
StoryRepository.list_top_recent. Контент дайджеста — не готовый текст, а
список story_ids: DigestRepository.stories_for_digest достаёт актуальные
Story (с их уже готовым summary из StoryUpdate) на момент отдачи клиенту,
а не замораживает снимок в момент генерации.
"""

from datetime import datetime, timedelta

from app.config.logging import logger
from app.config.settings import settings
from app.core.models import Digest
from app.storage.postgres import get_db
from app.storage.repositories.canonical_topic_repository import CanonicalTopicRepository
from app.storage.repositories.digest_repository import DigestRepository
from app.storage.repositories.story_repository import StoryRepository

# (digest_type, title, canonical_topic_slug | None, lookback_hours-getter)
# lookback_hours читается из settings лениво (через lambda), а не один раз
# при импорте модуля — чтобы тесты/окружение могли переопределить settings
# до вызова generate_digest без перезагрузки модуля.
DIGEST_CONFIGS: dict[str, dict] = {
    "morning": {
        "title": "Утренний дайджест",
        "canonical_topic_slug": None,
        "lookback_hours": lambda: settings.DIGEST_MORNING_LOOKBACK_HOURS,
    },
    "evening": {
        "title": "Вечерний дайджест",
        "canonical_topic_slug": None,
        "lookback_hours": lambda: settings.DIGEST_EVENING_LOOKBACK_HOURS,
    },
    "ai_weekly": {
        "title": "AI за неделю",
        "canonical_topic_slug": "ai",
        "lookback_hours": lambda: settings.DIGEST_WEEKLY_TOPIC_LOOKBACK_HOURS,
    },
    "politics_daily": {
        "title": "Политика сегодня",
        "canonical_topic_slug": "politics",
        "lookback_hours": lambda: settings.DIGEST_DAILY_TOPIC_LOOKBACK_HOURS,
    },
    "economy_daily": {
        "title": "Экономика за сутки",
        "canonical_topic_slug": "economy",
        "lookback_hours": lambda: settings.DIGEST_DAILY_TOPIC_LOOKBACK_HOURS,
    },
}


def generate_digest(digest_type: str, now: datetime | None = None) -> Digest | None:
    """
    Собирает один дайджест заданного типа и сохраняет его в БД. Возвращает
    None, если для этого типа не нашлось ни одной подходящей Story за
    окно — пустой дайджест никого не интересует и не сохраняется.
    """
    config = DIGEST_CONFIGS.get(digest_type)
    if not config:
        raise ValueError(f"Unknown digest_type: {digest_type!r}. Known: {sorted(DIGEST_CONFIGS)}")

    now = now or datetime.utcnow()
    lookback_hours = config["lookback_hours"]()
    period_start = now - timedelta(hours=lookback_hours)

    with get_db() as db:
        canonical_topic_id = None
        slug = config["canonical_topic_slug"]
        if slug:
            canonical_topic = CanonicalTopicRepository(db).get_by_slug(slug)
            if not canonical_topic:
                logger.warning(f"Digest '{digest_type}': canonical topic slug '{slug}' not found, skipping")
                return None
            canonical_topic_id = canonical_topic.id

        stories = StoryRepository(db).list_top_recent(
            since=period_start,
            until=now,
            canonical_topic_id=canonical_topic_id,
            limit=settings.DIGEST_STORY_LIMIT,
        )
        if not stories:
            logger.info(f"Digest '{digest_type}': no stories in the last {lookback_hours}h, skipping")
            return None

        digest = DigestRepository(db).create(
            digest_type=digest_type,
            title=config["title"],
            story_ids=[story.id for story in stories],
            period_start=period_start,
            period_end=now,
        )
        logger.info(f"Digest '{digest_type}' generated with {len(stories)} stories")
        return digest


def generate_all_scheduled_digests(digest_types: list[str], now: datetime | None = None) -> dict[str, int]:
    """Прогоняет generate_digest по списку типов разом — для шедулера/cron-джобы. Возвращает digest_type -> число попавших в него Story (0, если пропущен)."""
    result: dict[str, int] = {}
    for digest_type in digest_types:
        digest = generate_digest(digest_type, now=now)
        result[digest_type] = len(digest.story_ids) if digest else 0
    return result
