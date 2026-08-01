"""
Одноразовый скрипт: создаёт стартовый набор системных топиков (is_system=True)
для экрана выбора тем при регистрации, и сразу прогоняет по ним discovery,
чтобы у только что подписавшегося пользователя уже была лента статей.

Запуск:
    poetry run python scripts/seed_system_topics.py

Можно запускать повторно — get_or_create не создаёт дублей по query,
а discovery просто добавит свежие статьи поверх уже накопленных.
"""
import asyncio
from app.storage.postgres import init_db, get_db
from app.storage.repositories.topic_repository import TopicRepository
from app.pipeline import run_discovery_cycle
from app.config.logging import logger

# (query для discovery, человекочитаемый label, язык)
SYSTEM_TOPICS = [
    ("искусственный интеллект", "Искусственный интеллект", "ru"),
    ("технологии и гаджеты", "Технологии", "ru"),
    ("наука и открытия", "Наука", "ru"),
    ("экономика и рынки", "Экономика", "ru"),
    ("криптовалюты", "Криптовалюты", "ru"),
    ("мировая политика", "Мировая политика", "ru"),
    ("политика России", "Политика России", "ru"),
    ("спорт", "Спорт", "ru"),
    ("здоровье и медицина", "Здоровье", "ru"),
    ("кино и сериалы", "Кино и сериалы", "ru"),
    ("музыка", "Музыка", "ru"),
    ("космос", "Космос", "ru"),
    ("климат и экология", "Экология", "ru"),
    ("стартапы и бизнес", "Стартапы", "ru"),
    ("видеоигры", "Игры", "ru"),
    ("автомобили", "Автомобили", "ru"),
    ("путешествия", "Путешествия", "ru"),
]


async def main():
    init_db()

    topics_info = []
    with get_db() as db:
        repo = TopicRepository(db)
        for query, label, language in SYSTEM_TOPICS:
            topic = repo.get_or_create(query=query, label=label, is_system=True)
            topic.language = language
            repo.commit()
            topics_info.append((topic.id, topic.query, topic.label))

    logger.info(f"Создано/найдено {len(topics_info)} системных топиков. Запускаю discovery по каждому...")

    for topic_id, query, label in topics_info:
        try:
            result = await run_discovery_cycle(query=query, topic_id=topic_id, limit=40)
            logger.info(
                f"[{label}] discovered={result['discovered']} "
                f"new={result['new_articles']} stories={result['stories']}"
            )
        except Exception as e:
            logger.error(f"[{label}] discovery failed: {e}")

    logger.info("Сидинг системных топиков завершён.")


if __name__ == "__main__":
    asyncio.run(main())