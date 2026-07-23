"""
Interest Score — числовой сигнал интереса пользователя к конкретной Story,
считается из накопленного UserAction. Пока это простая взвешенная сумма,
учитывает не только явный
лайк/дизлайк, но и неявное поведение (дочитал ли, сразу ли закрыл).
"""

from app.config.settings import settings
from app.core.models import UserAction


def compute_interest_score(action: UserAction) -> int:
    """
    Считает Interest Score для одного UserAction. Сигналы независимы и
    складываются — пользователь одновременно может и лайкнуть, и добавить в
    закладки, и дочитать один и тот же материал.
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

    return score