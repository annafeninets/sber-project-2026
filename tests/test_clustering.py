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
