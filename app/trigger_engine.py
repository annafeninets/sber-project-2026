"""
Trigger Engine — "Следить за: OpenAI / NVIDIA / Ukraine".

    Story Updated
        ↓
    Topic == UserTrigger?
        ↓ yes
    создать Notification

UserTrigger привязан к Topic (не к CanonicalTopic): пользователь следит за
конкретным своим discovery-топиком — тем же topic_id, что уже
привязывается к Story при discovery-прогоне под этим топиком (см.
app.pipeline._persist_stories). Поэтому сопоставление здесь — прямое
сравнение id через обратный индекс UserTriggerRepository.list_user_ids_for_topic,
без дополнительного NLP/keyword-сопоставления по заголовкам.

check_triggers_for_story не пишет и не коммитит сама Story/StoryUpdate —
только читает story.topic_id и создаёт Notification для подписанных
пользователей, идемпотентно (см. NotificationRepository.exists_for_update).
"""

from app.config.logging import logger
from app.core.models import Notification, Story, StoryUpdate
from app.storage.postgres import get_db
from app.storage.repositories.notification_repository import NotificationRepository
from app.storage.repositories.user_trigger_repository import UserTriggerRepository


def check_triggers_for_story(db, story: Story, update: StoryUpdate) -> list[Notification]:
    """
    Для одной Story/StoryUpdate — находит всех пользователей, следящих за
    story.topic_id, и заводит им Notification, если для этого story_update_id
    у пользователя такого уведомления ещё нет.
    """
    if story.topic_id is None:
        # Story без discovery-топика (например, из background-режима без
        # query) — не за чем следить, Trigger Engine здесь бессилен.
        return []

    trigger_repo = UserTriggerRepository(db)
    notification_repo = NotificationRepository(db)

    user_ids = trigger_repo.list_user_ids_for_topic(story.topic_id)
    if not user_ids:
        return []

    topic_label = story.topic or "теме"
    message = f'Новое обновление по теме "{topic_label}": {story.title}'

    created: list[Notification] = []
    for user_id in user_ids:
        if notification_repo.exists_for_update(user_id, update.id):
            continue
        trigger = trigger_repo.get_for_user_topic(user_id, story.topic_id)
        created.append(
            notification_repo.create(
                user_id=user_id,
                story_id=story.id,
                story_update_id=update.id,
                trigger_id=trigger.id if trigger else None,
                message=message,
            )
        )
    return created


def check_triggers_for_stories(story_ids: list[int]) -> int:
    """
    Точка входа для discovery-пайплайна (см. app.pipeline.run_discovery_cycle,
    вызывается тем же способом, что и _tag_story_topics — через
    asyncio.to_thread сразу после разметки тем). Берёт для каждой Story её
    самое свежее обновление (get_latest_update — вне зависимости от того,
    прочитано оно кем-то или нет, в отличие от get_open_update: уведомление
    должно уйти о самом факте нового батча, а не только пока он "открыт").
    """
    if not story_ids:
        return 0
    from app.storage.repositories.story_repository import StoryRepository

    total_created = 0
    with get_db() as db:
        story_repo = StoryRepository(db)
        for story_id in story_ids:
            story = story_repo.get_by_id(story_id)
            if not story:
                continue
            update = story_repo.get_latest_update(story_id)
            if not update:
                continue
            created = check_triggers_for_story(db, story, update)
            total_created += len(created)
    if total_created:
        logger.info(f"Trigger Engine: created {total_created} notification(s)")
    return total_created