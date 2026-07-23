from types import SimpleNamespace

from app.personalization import compute_interest_score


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
    )
    defaults.update(overrides)
    return SimpleNamespace(**defaults)


def test_like_adds_positive_score() -> None:
    assert compute_interest_score(_action(liked=True)) == 5


def test_dislike_adds_negative_score() -> None:
    assert compute_interest_score(_action(disliked=True)) == -5


def test_bookmark_adds_positive_score() -> None:
    assert compute_interest_score(_action(bookmarked=True)) == 3


def test_completed_read_adds_positive_score() -> None:
    action = _action(opened=True, scroll_depth=0.95, read_time_seconds=120, progress_reported=True)
    assert compute_interest_score(action) == 2


def test_quick_close_subtracts_score() -> None:
    action = _action(opened=True, read_time_seconds=1, scroll_depth=0.05, progress_reported=True)
    assert compute_interest_score(action) == -2


def test_just_opened_without_any_progress_report_is_not_penalized() -> None:
    """
    Регресс: сразу после record_open(), ещё до того как фронтенд прислал
    read_time/scroll_depth, оценка не должна выглядеть как "сразу закрыл" —
    read_time_seconds/scroll_depth по умолчанию нули, но progress_reported
    ещё False, а не подтверждённо низкая вовлечённость.
    """
    action = _action(opened=True)
    assert compute_interest_score(action) == 0


def test_signals_are_independent_and_additive() -> None:
    action = _action(liked=True, bookmarked=True, opened=True, scroll_depth=0.9, progress_reported=True)
    assert compute_interest_score(action) == 5 + 3 + 2


def test_neutral_action_scores_zero() -> None:
    assert compute_interest_score(_action()) == 0