"""
Тесты на две чистые функции обогащения карточки Story для AI Feed:
- app.pipeline.story_trust_score — "достоверность"
- app.api.main._top_entities — "главные сущности"

get_popularity_stats (UserActionRepository) сюда не входит: как и остальные
репозитории в этом проекте, он строит реальный SQL-запрос и не покрывается
юнит-тестом без настоящей БД (в проекте нет инфраструктуры для этого — см.
SourceQualityRepository._aggregate, тоже без прямого теста).
"""

from types import SimpleNamespace

from app import pipeline
from app.api import main

_top_entities = main._top_entities
story_trust_score = pipeline.story_trust_score


def _article(source_type, **overrides):
    defaults = dict(source_type=source_type, entities=None)
    defaults.update(overrides)
    return SimpleNamespace(**defaults)


def test_trust_score_is_one_when_all_articles_are_non_generic_sources() -> None:
    articles = [_article("rss"), _article("thenewsapi")]
    assert story_trust_score(articles) == 1.0


def test_trust_score_is_zero_when_all_articles_are_generic_search() -> None:
    articles = [_article("tavily"), _article("serper"), _article("brave")]
    assert story_trust_score(articles) == 0.0


def test_trust_score_is_fraction_of_non_generic_sources() -> None:
    articles = [_article("rss"), _article("tavily"), _article("serper"), _article("thenewsapi")]
    assert story_trust_score(articles) == 0.5


def test_trust_score_ignores_articles_with_unknown_source_type() -> None:
    """
    Легаси-статьи без source_type (сохранены до появления этой колонки) не
    должны занижать/завышать достоверность — они просто не участвуют в расчёте.
    """
    articles = [_article("rss"), _article(None), _article(None)]
    assert story_trust_score(articles) == 1.0


def test_trust_score_is_neutral_when_no_article_has_a_known_source_type() -> None:
    articles = [_article(None), _article(None)]
    assert story_trust_score(articles) == 0.5


def test_trust_score_of_empty_story_is_neutral() -> None:
    assert story_trust_score([]) == 0.5


def test_top_entities_ranks_by_number_of_articles_not_mentions() -> None:
    """OpenAI встречается в 1 статье 3 раза, Google — в 2 статьях по разу: Google должен быть выше."""
    articles = [
        _article("rss", entities=[{"text": "OpenAI", "type": "ORG"}] * 3),
        _article("rss", entities=[{"text": "Google", "type": "ORG"}]),
        _article("rss", entities=[{"text": "Google", "type": "ORG"}]),
    ]

    result = _top_entities(articles, limit=5)

    assert result[0] == {"text": "Google", "type": "ORG"}
    assert {"text": "OpenAI", "type": "ORG"} in result


def test_top_entities_distinguishes_same_text_different_type() -> None:
    articles = [
        _article("rss", entities=[{"text": "OpenAI", "type": "ORG"}]),
        _article("rss", entities=[{"text": "OpenAI", "type": "MISC"}]),
    ]

    result = _top_entities(articles, limit=5)

    assert {"text": "OpenAI", "type": "ORG"} in result
    assert {"text": "OpenAI", "type": "MISC"} in result


def test_top_entities_respects_limit() -> None:
    articles = [_article("rss", entities=[{"text": f"Entity{i}", "type": "MISC"} for i in range(10)])]

    result = _top_entities(articles, limit=3)

    assert len(result) == 3


def test_top_entities_handles_articles_without_entities() -> None:
    articles = [_article("rss", entities=None), _article("rss", entities=[])]
    assert _top_entities(articles) == []
