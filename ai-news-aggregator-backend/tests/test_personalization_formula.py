"""
Тесты на итоговую формулу персонализации ленты —
app.personalization.compute_freshness / compute_personalized_score.

compute_interest_score (Interest Score одного UserAction, включая decay)
покрыт отдельно в test_personalization.py — здесь тестируется только то,
как четыре сигнала (explicit/interest/freshness/relevance) объединяются в
один рейтинг для сортировки GET /stories.
"""

from datetime import datetime, timedelta

import pytest

from app import personalization
from app.config.settings import settings
from app.personalization import compute_freshness, compute_personalized_score

_NOW = datetime(2026, 1, 1, 12, 0, 0)


def _weights(monkeypatch, *, explicit=1.0, interest=1.0, freshness=1.0, relevance=1.0, half_life=18.0):
    monkeypatch.setattr(settings, "PERSONALIZATION_WEIGHT_EXPLICIT", explicit)
    monkeypatch.setattr(settings, "PERSONALIZATION_WEIGHT_INTEREST", interest)
    monkeypatch.setattr(settings, "PERSONALIZATION_WEIGHT_FRESHNESS", freshness)
    monkeypatch.setattr(settings, "PERSONALIZATION_WEIGHT_RELEVANCE", relevance)
    monkeypatch.setattr(settings, "PERSONALIZATION_FRESHNESS_HALF_LIFE_HOURS", half_life)


def _score(monkeypatch, **overrides):
    defaults = dict(
        published_at=_NOW,
        trust_score=0.0,
        story_topic_ids=[],
        story_topic_id=None,
        subscribed_topic_ids=set(),
        triggered_topic_ids=set(),
        topic_affinity={},
        now=_NOW,
    )
    defaults.update(overrides)
    return compute_personalized_score(**defaults)


# --- compute_freshness ---


def test_freshness_is_one_at_publication_moment() -> None:
    assert compute_freshness(_NOW, now=_NOW) == 1.0


def test_freshness_halves_after_one_half_life(monkeypatch) -> None:
    monkeypatch.setattr(settings, "PERSONALIZATION_FRESHNESS_HALF_LIFE_HOURS", 18.0)
    assert compute_freshness(_NOW - timedelta(hours=18), now=_NOW) == pytest.approx(0.5)


def test_freshness_never_exceeds_one_for_a_published_at_in_the_future(monkeypatch) -> None:
    """Рассинхрон часов/будущий published_at не должен давать freshness > 1.0 — age_hours клэмпится к нулю."""
    monkeypatch.setattr(settings, "PERSONALIZATION_FRESHNESS_HALF_LIFE_HOURS", 18.0)
    assert compute_freshness(_NOW + timedelta(hours=5), now=_NOW) == 1.0


def test_freshness_approaches_zero_for_very_old_stories(monkeypatch) -> None:
    monkeypatch.setattr(settings, "PERSONALIZATION_FRESHNESS_HALF_LIFE_HOURS", 18.0)
    score = compute_freshness(_NOW - timedelta(days=30), now=_NOW)
    assert 0 <= score < 0.01


# --- compute_personalized_score: explicit ---


def test_explicit_contributes_nothing_when_not_subscribed(monkeypatch) -> None:
    _weights(monkeypatch, explicit=2.0, interest=0.0, freshness=0.0, relevance=0.0)
    score = _score(monkeypatch, story_topic_id=7, subscribed_topic_ids={99})
    assert score == 0.0


def test_explicit_contributes_nothing_when_story_has_no_discovery_topic(monkeypatch) -> None:
    _weights(monkeypatch, explicit=2.0, interest=0.0, freshness=0.0, relevance=0.0)
    score = _score(monkeypatch, story_topic_id=None, subscribed_topic_ids={7})
    assert score == 0.0


def test_explicit_contributes_full_weight_when_user_has_a_trigger_on_the_story_topic(monkeypatch) -> None:
    """
    UserTrigger ("следить за темой") — самый сильный явный сигнал, сильнее
    просто подписки на топик в ленте. Даёт полный вес, даже без подписки.
    """
    _weights(monkeypatch, explicit=2.0, interest=0.0, freshness=0.0, relevance=0.0)
    score = _score(monkeypatch, story_topic_id=7, subscribed_topic_ids=set(), triggered_topic_ids={7})
    assert score == 2.0


def test_explicit_contributes_a_lesser_score_for_plain_subscription_without_a_trigger(monkeypatch) -> None:
    """Подписка без триггера — тоже явный сигнал, но слабее полного веса."""
    monkeypatch.setattr(settings, "PERSONALIZATION_EXPLICIT_SUBSCRIBED_SCORE", 0.6)
    _weights(monkeypatch, explicit=2.0, interest=0.0, freshness=0.0, relevance=0.0)
    score = _score(monkeypatch, story_topic_id=7, subscribed_topic_ids={7}, triggered_topic_ids=set())
    assert score == pytest.approx(1.2)  # 2.0 * 0.6


def test_explicit_does_not_double_count_subscription_and_trigger_together(monkeypatch) -> None:
    """
    Подписка и триггер на один и тот же топик — не складываются: это один и
    тот же по сути сигнал ("мне интересна эта тема"), берётся максимум
    (полный вес от триггера), а не сумма 1.0 + 0.6.
    """
    monkeypatch.setattr(settings, "PERSONALIZATION_EXPLICIT_SUBSCRIBED_SCORE", 0.6)
    _weights(monkeypatch, explicit=2.0, interest=0.0, freshness=0.0, relevance=0.0)
    score = _score(monkeypatch, story_topic_id=7, subscribed_topic_ids={7}, triggered_topic_ids={7})
    assert score == 2.0


# --- compute_personalized_score: interest ---


def test_interest_uses_max_affinity_across_matched_topics_not_average(monkeypatch) -> None:
    """
    Регресс: Story обычно размечена несколькими canonical_topics сразу.
    Если пользователю интересна только одна из них, эта тема не должна
    размываться средним по остальным, ни при чём не относящимся темам —
    берётся максимум.
    """
    _weights(monkeypatch, explicit=0.0, interest=1.0, freshness=0.0, relevance=0.0)
    max_affinity = personalization._MAX_PLAUSIBLE_TOPIC_AFFINITY
    score = _score(
        monkeypatch,
        story_topic_ids=[1, 2, 3],
        topic_affinity={1: max_affinity, 2: -max_affinity, 3: 0.0},
    )
    assert score == pytest.approx(1.0)


def test_interest_ignores_topics_the_story_is_not_tagged_with(monkeypatch) -> None:
    _weights(monkeypatch, explicit=0.0, interest=1.0, freshness=0.0, relevance=0.0)
    max_affinity = personalization._MAX_PLAUSIBLE_TOPIC_AFFINITY
    score = _score(
        monkeypatch,
        story_topic_ids=[1],
        topic_affinity={1: 0.0, 999: max_affinity},  # 999 не относится к этой Story
    )
    assert score == 0.0


def test_interest_is_zero_when_no_matched_topic_has_a_known_affinity(monkeypatch) -> None:
    """Пользователь ни разу не взаимодействовал ни с одной темой этой Story — нейтральный сигнал, не штраф."""
    _weights(monkeypatch, explicit=0.0, interest=1.0, freshness=0.0, relevance=0.0)
    score = _score(monkeypatch, story_topic_ids=[1, 2], topic_affinity={})
    assert score == 0.0


def test_interest_normalizes_and_clamps_extreme_affinity_to_positive_one(monkeypatch) -> None:
    _weights(monkeypatch, explicit=0.0, interest=1.0, freshness=0.0, relevance=0.0)
    score = _score(monkeypatch, story_topic_ids=[1], topic_affinity={1: 999.0})
    assert score == 1.0


def test_interest_normalizes_and_clamps_extreme_negative_affinity_to_negative_one(monkeypatch) -> None:
    _weights(monkeypatch, explicit=0.0, interest=1.0, freshness=0.0, relevance=0.0)
    score = _score(monkeypatch, story_topic_ids=[1], topic_affinity={1: -999.0})
    assert score == -1.0


# --- compute_personalized_score: freshness / relevance components use the configured weight ---


def test_freshness_component_is_scaled_by_its_weight(monkeypatch) -> None:
    _weights(monkeypatch, explicit=0.0, interest=0.0, freshness=3.0, relevance=0.0, half_life=18.0)
    score = _score(monkeypatch, published_at=_NOW - timedelta(hours=18))
    assert score == pytest.approx(1.5)  # 3.0 * 0.5


def test_relevance_component_passes_trust_score_through_scaled_by_its_weight(monkeypatch) -> None:
    _weights(monkeypatch, explicit=0.0, interest=0.0, freshness=0.0, relevance=2.0)
    score = _score(monkeypatch, trust_score=0.75)
    assert score == pytest.approx(1.5)  # 2.0 * 0.75


def test_all_four_components_sum_together(monkeypatch) -> None:
    _weights(monkeypatch, explicit=1.0, interest=1.0, freshness=1.0, relevance=1.0, half_life=18.0)
    max_affinity = personalization._MAX_PLAUSIBLE_TOPIC_AFFINITY
    score = _score(
        monkeypatch,
        published_at=_NOW,  # freshness = 1.0
        trust_score=1.0,  # relevance = 1.0
        story_topic_ids=[1],
        story_topic_id=7,
        triggered_topic_ids={7},  # explicit = 1.0 (full weight, via trigger not plain subscription)
        topic_affinity={1: max_affinity},  # interest = 1.0
    )
    assert score == pytest.approx(4.0)
