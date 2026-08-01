"""
Interest Score — числовой сигнал интереса пользователя к конкретной Story,
считается из накопленного UserAction: взвешенная сумма явных и неявных
сигналов вовлечённости (лайк/дизлайк/закладка/дочитал/сразу закрыл),
домноженная на экспоненциальное затухание по времени последнего действия
(см. INTEREST_SCORE_DECAY_* в settings.py) — учитывает не только явный
лайк/дизлайк, но и неявное поведение, и то, насколько оно свежее.

Этот же модуль содержит итоговую формулу персонализации ленты —
compute_personalized_score — которая объединяет явные предпочтения,
неявный Interest Score, свежесть и релевантность (достоверность) в один
рейтинг для сортировки /stories.
"""

from datetime import datetime

from app.config.settings import settings
from app.core.models import UserAction

# Верхняя граница правдоподобного среднего Interest Score по одной теме —
# лайк + дочитывание почти всегда идут вместе на реально интересном для
# пользователя материале. Используется только для нормализации
# interest_affinity в compute_personalized_score, на сам Interest Score не
# влияет.
_MAX_PLAUSIBLE_TOPIC_AFFINITY = settings.INTEREST_SCORE_LIKE + settings.INTEREST_SCORE_COMPLETED_READ


def compute_interest_score(action: UserAction, now: datetime | None = None) -> float:
    """
    Считает Interest Score для одного UserAction. Сигналы независимы и
    складываются — пользователь одновременно может и лайкнуть, и добавить в
    закладки, и дочитать один и тот же материал.

    Если INTEREST_SCORE_DECAY_ENABLED — сумма домножается на экспоненциально
    затухающий по UserAction.updated_at множитель (та же формула, что и
    compute_freshness): вовлечённость месячной давности не должна значить
    столько же для персонализации, сколько вчерашняя. Множитель применяется
    поверх уже сохранённых сырых сигналов — сам UserAction не переписывается
    и не теряет исходные данные.
    """
    score = 0

    if action.liked:
        score += settings.INTEREST_SCORE_LIKE
    if action.disliked:
        score += settings.INTEREST_SCORE_DISLIKE
    if action.bookmarked:
        score += settings.INTEREST_SCORE_BOOKMARK

    if action.opened and action.scroll_depth >= settings.INTEREST_SCORE_COMPLETION_SCROLL_DEPTH:
        score += settings.INTEREST_SCORE_COMPLETED_READ

    if (
        action.progress_reported
        and action.read_time_seconds <= settings.INTEREST_SCORE_QUICK_CLOSE_SECONDS
        and action.scroll_depth <= settings.INTEREST_SCORE_QUICK_CLOSE_SCROLL_DEPTH
    ):
        score += settings.INTEREST_SCORE_QUICK_CLOSE

    if not settings.INTEREST_SCORE_DECAY_ENABLED:
        return float(score)

    now = now or datetime.utcnow()
    age_hours = max((now - action.updated_at).total_seconds() / 3600, 0.0)
    decay = 0.5 ** (age_hours / settings.INTEREST_SCORE_DECAY_HALF_LIFE_HOURS)
    return score * decay


def compute_freshness(published_at: datetime, now: datetime | None = None) -> float:
    """
    Экспоненциальное затухание свежести: 1.0 в момент публикации, падает
    вдвое каждые PERSONALIZATION_FRESHNESS_HALF_LIFE_HOURS часов. Не зависит
    от часового пояса — published_at ожидается уже в UTC (как и остальные
    datetime-поля в проекте).
    """
    now = now or datetime.utcnow()
    age_hours = max((now - published_at).total_seconds() / 3600, 0.0)
    half_life = settings.PERSONALIZATION_FRESHNESS_HALF_LIFE_HOURS
    return 0.5 ** (age_hours / half_life)


def compute_personalized_score(
    *,
    published_at: datetime,
    trust_score: float,
    story_topic_ids: list[int],
    story_topic_id: int | None,
    subscribed_topic_ids: set[int],
    triggered_topic_ids: set[int] = frozenset(),
    topic_affinity: dict[int, float],
    now: datetime | None = None,
) -> float:
    """
    Итоговый рейтинг для сортировки GET /stories — объединяет четыре
    независимых сигнала (веса — PERSONALIZATION_WEIGHT_*, см. settings.py):

    - explicit — явное предпочтение пользователя к Topic (discovery-запрос),
      который привёл к этой Story (story_topic_id — это
      app.core.models.Topic.id, НЕ canonical_topic_id). Не единый бинарный
      сигнал, а один из двух осознанных уровней (оба — явное действие
      пользователя, не взвешиваются непрерывно, как interest):
      - UserTrigger ("следить за темой", app.trigger_engine) — самый
        сильный явный сигнал: пользователь прямо попросил уведомлять его об
        обновлениях по этому топику. Даёт полный вес 1.0.
      - простая подписка на топик в ленте (UserTopic, subscribed_topic_ids)
        без триггера — тоже явное предпочтение, но слабее: пользователь
        хочет видеть такое в ленте, но не просил уведомлений. Даёт
        PERSONALIZATION_EXPLICIT_SUBSCRIBED_SCORE (< 1.0).
      Если оба сразу — не складываются (сигнал один и тот же по сути,
      "мне интересна эта тема"), берётся максимум, то есть 1.0.
    - interest — неявное поведение: средний Interest Score пользователя по
      canonical_topics этой Story (get_topic_affinity). Если тем
      несколько, берётся МАКСИМУМ, а не среднее — достаточно одной темы,
      которая пользователю интересна, чтобы поднять историю в ленте;
      усреднение размыло бы этот сигнал темами, которые ни при чём.
      Нормализуется в [-1, 1] по правдоподобному максимуму
      (_MAX_PLAUSIBLE_TOPIC_AFFINITY), чтобы веса были сопоставимы с
      остальными тремя сигналами (тоже в диапазоне ~[0, 1]).
    - freshness — экспоненциальное затухание по published_at.
    - relevance — достоверность истории (app.pipeline.story_trust_score),
      уже в диапазоне [0, 1].
    """
    now = now or datetime.utcnow()

    if story_topic_id is not None and story_topic_id in triggered_topic_ids:
        explicit = 1.0
    elif story_topic_id is not None and story_topic_id in subscribed_topic_ids:
        explicit = settings.PERSONALIZATION_EXPLICIT_SUBSCRIBED_SCORE
    else:
        explicit = 0.0

    if story_topic_ids:
        matched_affinities = [topic_affinity[tid] for tid in story_topic_ids if tid in topic_affinity]
        interest_raw = max(matched_affinities) if matched_affinities else 0.0
    else:
        interest_raw = 0.0
    interest = max(-1.0, min(1.0, interest_raw / _MAX_PLAUSIBLE_TOPIC_AFFINITY))

    freshness = compute_freshness(published_at, now=now)

    return (
        settings.PERSONALIZATION_WEIGHT_EXPLICIT * explicit
        + settings.PERSONALIZATION_WEIGHT_INTEREST * interest
        + settings.PERSONALIZATION_WEIGHT_FRESHNESS * freshness
        + settings.PERSONALIZATION_WEIGHT_RELEVANCE * trust_score
    )
