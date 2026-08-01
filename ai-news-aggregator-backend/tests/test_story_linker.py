from app.processing import story_linker


class FakeStory:
    """Достаточно атрибутов, чтобы вести себя как app.core.models.Story для этих тестов."""

    def __init__(self, id, centroid_embedding, article_count=1):
        self.id = id
        self.centroid_embedding = centroid_embedding
        self.article_count = article_count


def test_compute_centroid_returns_none_for_empty_input() -> None:
    assert story_linker.compute_centroid([]) is None


def test_compute_centroid_is_normalized() -> None:
    centroid = story_linker.compute_centroid([[1.0, 0.0], [0.6, 0.8]])
    norm = sum(c**2 for c in centroid) ** 0.5
    assert abs(norm - 1.0) < 1e-9


def test_find_matching_story_picks_most_similar_above_threshold() -> None:
    unrelated = FakeStory(id=1, centroid_embedding=[0.0, 1.0])
    continuation = FakeStory(id=2, centroid_embedding=[1.0, 0.0])

    match = story_linker.find_matching_story(
        [unrelated, continuation],
        centroid=[0.99, 0.05],
        similarity_threshold=0.72,
    )

    assert match is continuation


def test_find_matching_story_returns_none_when_nothing_similar_enough() -> None:
    unrelated = FakeStory(id=1, centroid_embedding=[0.0, 1.0])

    match = story_linker.find_matching_story(
        [unrelated],
        centroid=[1.0, 0.0],
        similarity_threshold=0.72,
    )

    assert match is None


def test_find_matching_story_skips_stories_without_centroid() -> None:
    no_centroid = FakeStory(id=1, centroid_embedding=None)

    match = story_linker.find_matching_story(
        [no_centroid],
        centroid=[1.0, 0.0],
        similarity_threshold=0.1,
    )

    assert match is None


def test_merge_centroid_is_weighted_by_existing_article_count() -> None:
    # 2 статьи уже дали centroid [1, 0]; 1 новая статья немного "оффкурс" —
    # итоговый центроид должен остаться ближе к исходному направлению
    # (весовое среднее), а не к новой статье в равной пропорции.
    merged, count = story_linker.merge_centroid(
        existing_centroid=[1.0, 0.0],
        existing_count=2,
        new_embeddings=[[0.0, 1.0]],
    )

    assert count == 3
    assert merged[0] > merged[1]  # старое направление всё ещё доминирует


def test_merge_centroid_with_no_existing_centroid_falls_back_to_new_average() -> None:
    merged, count = story_linker.merge_centroid(
        existing_centroid=None,
        existing_count=0,
        new_embeddings=[[1.0, 0.0], [0.0, 1.0]],
    )

    assert count == 2
    assert abs(merged[0] - merged[1]) < 1e-9
