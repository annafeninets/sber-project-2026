from datetime import datetime, timedelta

from app.processing.clustering import StoryBuilder


def test_articles_without_embeddings_do_not_shift_cluster_mapping() -> None:
    builder = StoryBuilder()
    articles = [
        {"title": "without vector"},
        {"title": "first", "embedding": [1.0, 0.0]},
        {"title": "second", "embedding": [1.0, 0.0]},
    ]

    stories = builder.build_stories(articles)

    assert [[article["title"] for article in story["articles"]] for story in stories] == [["first", "second"]]


def test_similar_articles_close_in_time_are_merged_into_one_story() -> None:
    builder = StoryBuilder()
    now = datetime(2026, 1, 1, 12, 0, 0)
    articles = [
        {"title": "GPT-5 announced", "embedding": [1.0, 0.0], "published_date": now.isoformat()},
        {
            "title": "GPT-5 details emerge",
            "embedding": [0.99, 0.01],
            "published_date": (now + timedelta(hours=5)).isoformat(),
        },
    ]

    stories = builder.build_stories(articles)

    assert len(stories) == 1
    assert stories[0]["size"] == 2


def test_similar_articles_far_apart_in_time_are_not_merged() -> None:
    """
    Похожие по формулировке, но разнесённые во времени статьи про разные
    релизы (например, GPT-4 и GPT-5) не должны схлопнуться в одну историю
    только потому, что их эмбеддинги похожи.
    """
    builder = StoryBuilder()
    now = datetime(2026, 1, 1, 12, 0, 0)
    articles = [
        {"title": "GPT-4 announced", "embedding": [1.0, 0.0], "published_date": now.isoformat()},
        {
            "title": "GPT-5 announced",
            "embedding": [0.99, 0.01],
            "published_date": (now + timedelta(hours=200)).isoformat(),
        },
    ]

    stories = builder.build_stories(articles)

    assert len(stories) == 2


def test_missing_published_date_does_not_block_clustering() -> None:
    """Если у одной из статей нет даты публикации — временное ограничение к паре не применяется."""
    builder = StoryBuilder()
    now = datetime(2026, 1, 1, 12, 0, 0)
    articles = [
        {"title": "has date", "embedding": [1.0, 0.0], "published_date": now.isoformat()},
        {"title": "no date", "embedding": [0.99, 0.01]},
    ]

    stories = builder.build_stories(articles)

    assert len(stories) == 1
    assert stories[0]["size"] == 2
