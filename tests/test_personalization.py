from datetime import datetime, timedelta
from types import SimpleNamespace

from app.config.settings import settings
from app.personalization import compute_interest_score, compute_personalized_score

_NOW = datetime(2026, 1, 1, 12, 0, 0)


def _action(**overrides) -> SimpleNamespace:
    defaults = dict(
        opened=False,
        read_time_seconds=0,
        scroll_depth=0.0,
        progress_reported=False,
        liked=False,
        disliked=False,
        bookmarked=False,
        shared=False,
        opened_source=False,
        updated_at=_NOW,
    )
    defaults.update(overrides)
    return SimpleNamespace(**defaults)


# Все тесты ниже передают now=_NOW явно, совпадающим с updated_at по
# умолчанию: age_hours=0, decay=1.0 — затухание не влияет на арифметику
# самих сигналов, которую проверяют эти тесты. Сам decay проверяется
# отдельными тестами ниже.


def test_like_adds_positive_score() -> None:
    assert compute_interest_score(_action(liked=True), now=_NOW) == 5


def test_dislike_adds_negative_score() -> None:
    assert compute_interest_score(_action(disliked=True), now=_NOW) == -5


def test_bookmark_adds_positive_score() -> None:
    assert compute_interest_score(_action(bookmarked=True), now=_NOW) == 3


def test_completed_read_adds_positive_score() -> None:
    action = _action(opened=True, scroll_depth=0.95, read_time_seconds=120, progress_reported=True)
    assert compute_interest_score(action, now=_NOW) == 2


def test_quick_close_subtracts_score() -> None:
    action = _action(opened=True, read_time_seconds=1, scroll_depth=0.05, progress_reported=True)
    assert compute_interest_score(action, now=_NOW) == -2


def test_just_opened_without_any_progress_report_is_not_penalized() -> None:
    """
    Регресс: сразу после record_open(), ещё до того как фронтенд прислал
    read_time/scroll_depth, оценка не должна выглядеть как "сразу закрыл" —
    read_time_seconds/scroll_depth по умолчанию нули, но progress_reported
    ещё False, а не подтверждённо низкая вовлечённость.
    """
    action = _action(opened=True)
    assert compute_interest_score(action, now=_NOW) == 0


def test_signals_are_independent_and_additive() -> None:
    action = _action(liked=True, bookmarked=True, opened=True, scroll_depth=0.9, progress_reported=True)
    assert compute_interest_score(action, now=_NOW) == 5 + 3 + 2


def test_neutral_action_scores_zero() -> None:
    assert compute_interest_score(_action(), now=_NOW) == 0


# --- затухание по времени (INTEREST_SCORE_DECAY_*) ---


def test_decay_is_neutral_immediately_after_the_action() -> None:
    action = _action(liked=True, updated_at=_NOW)
    assert compute_interest_score(action, now=_NOW) == 5


def test_decay_halves_score_after_one_half_life(monkeypatch) -> None:
    monkeypatch.setattr(settings, "INTEREST_SCORE_DECAY_HALF_LIFE_HOURS", 168.0)
    action = _action(liked=True, updated_at=_NOW - timedelta(hours=168))
    assert compute_interest_score(action, now=_NOW) == 2.5


def test_decay_approaches_zero_for_very_old_actions(monkeypatch) -> None:
    monkeypatch.setattr(settings, "INTEREST_SCORE_DECAY_HALF_LIFE_HOURS", 168.0)
    action = _action(liked=True, updated_at=_NOW - timedelta(days=365))
    score = compute_interest_score(action, now=_NOW)
    assert 0 <= score < 0.1


def test_decay_can_be_disabled_to_get_the_raw_sum(monkeypatch) -> None:
    monkeypatch.setattr(settings, "INTEREST_SCORE_DECAY_ENABLED", False)
    action = _action(liked=True, bookmarked=True, updated_at=_NOW - timedelta(days=365))
    assert compute_interest_score(action, now=_NOW) == 8


def test_decay_never_amplifies_a_negative_score_into_a_positive_one(monkeypatch) -> None:
    """Затухание — множитель на [0, 1], не должен переворачивать знак сигнала."""
    monkeypatch.setattr(settings, "INTEREST_SCORE_DECAY_HALF_LIFE_HOURS", 168.0)
    action = _action(disliked=True, updated_at=_NOW - timedelta(hours=168))
    assert compute_interest_score(action, now=_NOW) == -2.5


# --- compute_personalized_score ---


def _base_kwargs(**overrides):
    defaults = dict(
        published_at=_NOW,
        trust_score=0.5,
        story_topic_ids=[],
        story_topic_id=None,
        subscribed_topic_ids=set(),
        triggered_topic_ids=set(),
        topic_affinity={},
        now=_NOW,
    )
    defaults.update(overrides)
    return defaults


def test_trigger_outranks_plain_subscription(monkeypatch) -> None:
    """
    UserTrigger ("следить за темой") — более сильный явный сигнал, чем
    просто подписка на топик в ленте: обе истории одинаковы во всём, кроме
    explicit-сигнала, и триггерная должна получить более высокий рейтинг.
    """
    monkeypatch.setattr(settings, "PERSONALIZATION_EXPLICIT_SUBSCRIBED_SCORE", 0.6)

    subscribed_only = compute_personalized_score(
        **_base_kwargs(story_topic_id=1, subscribed_topic_ids={1}, triggered_topic_ids=set())
    )
    triggered = compute_personalized_score(
        **_base_kwargs(story_topic_id=1, subscribed_topic_ids=set(), triggered_topic_ids={1})
    )

    assert triggered > subscribed_only


def test_trigger_and_subscription_together_do_not_stack_beyond_trigger_alone() -> None:
    """Один и тот же смысловой сигнал ("мне интересна эта тема") не должен складываться дважды."""
    both = compute_personalized_score(
        **_base_kwargs(story_topic_id=1, subscribed_topic_ids={1}, triggered_topic_ids={1})
    )
    trigger_only = compute_personalized_score(
        **_base_kwargs(story_topic_id=1, subscribed_topic_ids=set(), triggered_topic_ids={1})
    )

    assert both == trigger_only


def test_no_explicit_signal_when_topic_is_neither_subscribed_nor_triggered() -> None:
    with_signal = compute_personalized_score(
        **_base_kwargs(story_topic_id=1, subscribed_topic_ids={1}, triggered_topic_ids=set())
    )
    without_signal = compute_personalized_score(
        **_base_kwargs(story_topic_id=1, subscribed_topic_ids=set(), triggered_topic_ids=set())
    )

    assert without_signal < with_signal


def test_no_topic_at_all_gives_zero_explicit_component() -> None:
    """story_topic_id=None (история без топика) не должна давать explicit-бонус ни от чего."""
    score = compute_personalized_score(
        **_base_kwargs(story_topic_id=None, subscribed_topic_ids={1}, triggered_topic_ids={1})
    )
    baseline = compute_personalized_score(**_base_kwargs(story_topic_id=None))

    assert score == baseline


def test_higher_topic_affinity_increases_score() -> None:
    low = compute_personalized_score(**_base_kwargs(story_topic_ids=[1], topic_affinity={1: 0.0}))
    high = compute_personalized_score(**_base_kwargs(story_topic_ids=[1], topic_affinity={1: 5.0}))

    assert high > low


def test_topic_affinity_uses_max_across_matched_topics_not_average() -> None:
    """Одной интересной темы из нескольких достаточно, чтобы поднять историю — не усредняется с незаинтересными."""
    one_good_topic = compute_personalized_score(
        **_base_kwargs(story_topic_ids=[1, 2], topic_affinity={1: 7.0, 2: -7.0})
    )
    both_neutral = compute_personalized_score(**_base_kwargs(story_topic_ids=[1, 2], topic_affinity={1: 0.0, 2: 0.0}))

    assert one_good_topic > both_neutral


def test_negative_topic_affinity_lowers_score_below_neutral() -> None:
    neutral = compute_personalized_score(**_base_kwargs(story_topic_ids=[1], topic_affinity={}))
    disliked_topic = compute_personalized_score(**_base_kwargs(story_topic_ids=[1], topic_affinity={1: -100.0}))

    assert disliked_topic < neutral


def test_fresher_story_scores_higher_than_older_one() -> None:
    fresh = compute_personalized_score(**_base_kwargs(published_at=_NOW))
    old = compute_personalized_score(**_base_kwargs(published_at=_NOW - timedelta(days=30)))

    assert fresh > old


def test_higher_trust_score_increases_final_score() -> None:
    trusted = compute_personalized_score(**_base_kwargs(trust_score=1.0))
    untrusted = compute_personalized_score(**_base_kwargs(trust_score=0.0))

    assert trusted > untrusted


def test_zero_weight_disables_that_signals_contribution(monkeypatch) -> None:
    monkeypatch.setattr(settings, "PERSONALIZATION_WEIGHT_RELEVANCE", 0.0)

    trusted = compute_personalized_score(**_base_kwargs(trust_score=1.0))
    untrusted = compute_personalized_score(**_base_kwargs(trust_score=0.0))

    assert trusted == untrusted
