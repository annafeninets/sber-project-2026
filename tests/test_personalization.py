from datetime import datetime, timedelta
from types import SimpleNamespace

from app.config.settings import settings
from app.personalization import compute_interest_score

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