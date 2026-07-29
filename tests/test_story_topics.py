"""
Тесты app.processing.story_topics.classify_story_topics — мульти-лейбл
разметка Story фиксированным справочником canonical_topics.

embedding_model подменяется фейком (та же причина, что и в
test_article_enrichment.py: тестируется наша логика — порог, лимит числа
меток, сортировка, устойчивость к падению модели, — а не сама BGE-M3).
"""

from app.core.models import StoryTopic
from app.processing import story_topics


class FakeEmbeddingModel:
    def __init__(self, vectors_by_text: dict[str, list[float]], story_vector: list[float]):
        self._vectors_by_text = vectors_by_text
        self._story_vector = story_vector

    def get_embeddings(self, texts: list[str]) -> list[list[float]]:
        return [self._vectors_by_text[text] for text in texts]

    def get_embedding(self, text: str) -> list[float]:
        return self._story_vector


def _reset_cache(monkeypatch) -> None:
    monkeypatch.setattr(story_topics, "_topic_embeddings", None)


def test_classify_story_topics_returns_all_labels_above_threshold_sorted(monkeypatch) -> None:
    _reset_cache(monkeypatch)
    seeds = story_topics.CANONICAL_TOPIC_SEEDS
    # Ортонормированный "мир": technology ближе всего к story_vector, ai чуть
    # дальше но всё ещё выше порога, остальные - явно ниже.
    vectors_by_text = {seeds["technology"]: [1.0, 0.0, 0.0], seeds["ai"]: [0.8, 0.6, 0.0]}
    for _slug, seed in seeds.items():
        vectors_by_text.setdefault(seed, [0.0, 0.0, 1.0])

    fake_model = FakeEmbeddingModel(vectors_by_text, story_vector=[1.0, 0.0, 0.0])
    monkeypatch.setattr(story_topics, "embedding_model", fake_model)
    monkeypatch.setattr(story_topics.settings, "STORY_TOPIC_TAGGING_ENABLED", True)
    monkeypatch.setattr(story_topics.settings, "STORY_TOPIC_MIN_SIMILARITY", 0.5)
    monkeypatch.setattr(story_topics.settings, "STORY_TOPIC_MAX_LABELS", 3)

    result = story_topics.classify_story_topics(
        "OpenAI выпустила новую модель, достаточно длинный текст для проверки порога длины"
    )

    assert result[0][0] == "technology"
    assert result[0][1] == 1.0
    assert result[1][0] == "ai"
    assert all(slug not in {slug for slug, _ in result} for slug in ("science", "sport"))


def test_classify_story_topics_respects_max_labels(monkeypatch) -> None:
    _reset_cache(monkeypatch)
    seeds = story_topics.CANONICAL_TOPIC_SEEDS
    # Всё выше порога - но max_labels должен обрезать список.
    vectors_by_text = {seed: [1.0, 0.0] for seed in seeds.values()}
    fake_model = FakeEmbeddingModel(vectors_by_text, story_vector=[1.0, 0.0])
    monkeypatch.setattr(story_topics, "embedding_model", fake_model)
    monkeypatch.setattr(story_topics.settings, "STORY_TOPIC_TAGGING_ENABLED", True)
    monkeypatch.setattr(story_topics.settings, "STORY_TOPIC_MIN_SIMILARITY", 0.1)
    monkeypatch.setattr(story_topics.settings, "STORY_TOPIC_MAX_LABELS", 2)

    result = story_topics.classify_story_topics("Текст статьи достаточно длинный для проверки порога длины текста")

    assert len(result) == 2


def test_classify_story_topics_returns_empty_when_disabled_or_short_text(monkeypatch) -> None:
    monkeypatch.setattr(story_topics.settings, "STORY_TOPIC_TAGGING_ENABLED", False)
    assert story_topics.classify_story_topics("Текст статьи достаточно длинный для проверки порога длины") == []

    monkeypatch.setattr(story_topics.settings, "STORY_TOPIC_TAGGING_ENABLED", True)
    assert story_topics.classify_story_topics("коротко") == []
    assert story_topics.classify_story_topics("") == []


def test_classify_story_topics_swallows_model_errors(monkeypatch) -> None:
    _reset_cache(monkeypatch)

    class BrokenModel:
        def get_embeddings(self, texts):
            raise RuntimeError("model not loaded")

        def get_embedding(self, text):
            raise RuntimeError("model not loaded")

    monkeypatch.setattr(story_topics, "embedding_model", BrokenModel())
    monkeypatch.setattr(story_topics.settings, "STORY_TOPIC_TAGGING_ENABLED", True)

    result = story_topics.classify_story_topics(
        "Текст статьи достаточно длинный, чтобы пройти порог в тридцать символов"
    )

    assert result == []


def test_story_topic_model_matches_similarity_column_used_by_repository() -> None:
    link = StoryTopic(story_id=1, canonical_topic_id=2, similarity=0.73)

    assert link.similarity == 0.73
