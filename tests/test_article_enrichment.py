"""
Тесты обёрток над KeyBERT/spaCy (app.processing.keywords/ner) и над
_enrich_article (app.ingestion.pipeline).
"""

from app.ingestion import pipeline as ingestion_pipeline
from app.processing import keywords, ner

# --------------------------------------------------------------------------
# keywords.py
# --------------------------------------------------------------------------


class FakeKeyBERT:
    def __init__(self, pairs):
        self.pairs = pairs
        self.calls: list[tuple[str, dict]] = []

    def extract_keywords(self, text, **kwargs):
        self.calls.append((text, kwargs))
        return self.pairs


def test_extract_keywords_returns_phrases_ranked_by_keybert(monkeypatch) -> None:
    fake = FakeKeyBERT([("искусственный интеллект", 0.82), ("openai", 0.61)])
    monkeypatch.setattr(keywords, "_get_kw_model", lambda: fake)

    result = keywords.extract_keywords(
        "Статья про искусственный интеллект и компанию OpenAI, достаточно длинная для проверки", limit=2
    )

    assert result == ["искусственный интеллект", "openai"]
    assert fake.calls[0][1]["top_n"] == 2


def test_extract_keywords_returns_empty_for_short_or_missing_text() -> None:
    assert keywords.extract_keywords("коротко") == []
    assert keywords.extract_keywords("") == []
    assert keywords.extract_keywords(None) == [] # type: ignore


def test_extract_keywords_swallows_model_errors(monkeypatch) -> None:
    class BrokenKeyBERT:
        def extract_keywords(self, *args, **kwargs):
            raise RuntimeError("model not loaded")

    monkeypatch.setattr(keywords, "_get_kw_model", lambda: BrokenKeyBERT())

    result = keywords.extract_keywords("Текст статьи достаточно длинный, чтобы пройти порог в тридцать символов")

    assert result == []


# --------------------------------------------------------------------------
# ner.py
# --------------------------------------------------------------------------


class FakeEntity:
    def __init__(self, text: str, label: str):
        self.text = text
        self.label_ = label


class FakeDoc:
    def __init__(self, ents):
        self.ents = ents


class FakeNLP:
    def __init__(self, ents):
        self._ents = ents

    def __call__(self, text):
        return FakeDoc(self._ents)


def test_extract_entities_maps_spacy_labels_and_ranks_by_frequency(monkeypatch) -> None:
    fake_nlp = FakeNLP(
        [
            FakeEntity("Сэм Альтман", "PER"),
            FakeEntity("OpenAI", "ORG"),
            FakeEntity("Сэм Альтман", "PER"),
            FakeEntity("США", "GPE"),
        ]
    )
    monkeypatch.setattr(ner, "_get_nlp", lambda: fake_nlp)

    result = ner.extract_entities(
        "Текст статьи достаточно длинный, чтобы пройти порог в тридцать символов", limit=10
    )

    assert result[0] == {"text": "Сэм Альтман", "type": "PER"}  # встретился дважды -> первый по частоте
    assert {"text": "OpenAI", "type": "ORG"} in result
    assert {"text": "США", "type": "LOC"} in result  # GPE -> LOC по _LABEL_MAP


def test_extract_entities_returns_empty_for_short_or_missing_text() -> None:
    assert ner.extract_entities("коротко") == []
    assert ner.extract_entities(None) == [] # type: ignore


def test_extract_entities_swallows_model_errors(monkeypatch) -> None:
    class BrokenNLP:
        def __call__(self, text):
            raise RuntimeError("model not loaded")

    monkeypatch.setattr(ner, "_get_nlp", lambda: BrokenNLP())

    result = ner.extract_entities("Текст статьи достаточно длинный, чтобы пройти порог в тридцать символов")

    assert result == []


# --------------------------------------------------------------------------
# app.ingestion.pipeline._enrich_article
# --------------------------------------------------------------------------


def test_enrich_article_calls_all_three_steps_when_enabled(monkeypatch) -> None:
    monkeypatch.setattr(ingestion_pipeline.settings, "ARTICLE_ENRICHMENT_ENABLED", True)
    monkeypatch.setattr(ingestion_pipeline.settings, "KEYWORDS_PER_ARTICLE", 5)
    monkeypatch.setattr(ingestion_pipeline.settings, "ENTITIES_PER_ARTICLE", 7)
    monkeypatch.setattr(ingestion_pipeline, "extract_keywords", lambda text, limit: ["ии", "openai"] if limit == 5 else [])
    monkeypatch.setattr(
        ingestion_pipeline,
        "extract_entities",
        lambda text, limit: [{"text": "OpenAI", "type": "ORG"}] if limit == 7 else [],
    )
    monkeypatch.setattr(ingestion_pipeline, "classify_topic", lambda text, title: "technology")

    keywords_result, entities_result, category = ingestion_pipeline._enrich_article("текст статьи", "заголовок")

    assert keywords_result == ["ии", "openai"]
    assert entities_result == [{"text": "OpenAI", "type": "ORG"}]
    assert category == "technology"


def test_enrich_article_skips_when_disabled(monkeypatch) -> None:
    monkeypatch.setattr(ingestion_pipeline.settings, "ARTICLE_ENRICHMENT_ENABLED", False)
    calls = []
    monkeypatch.setattr(ingestion_pipeline, "extract_keywords", lambda *a, **kw: calls.append("keywords"))
    monkeypatch.setattr(ingestion_pipeline, "extract_entities", lambda *a, **kw: calls.append("entities"))
    monkeypatch.setattr(ingestion_pipeline, "classify_topic", lambda *a, **kw: calls.append("topic"))

    result = ingestion_pipeline._enrich_article("текст статьи", "заголовок")

    assert result == (None, None, None)
    assert calls == []


def test_enrich_article_skips_when_text_is_empty(monkeypatch) -> None:
    monkeypatch.setattr(ingestion_pipeline.settings, "ARTICLE_ENRICHMENT_ENABLED", True)
    calls = []
    monkeypatch.setattr(ingestion_pipeline, "extract_keywords", lambda *a, **kw: calls.append("keywords"))

    result = ingestion_pipeline._enrich_article(None, "заголовок")

    assert result == (None, None, None)
    assert calls == []


def test_enrich_article_normalizes_empty_lists_to_none(monkeypatch) -> None:
    """extract_keywords/extract_entities возвращают [] на пустой/непригодный текст - _enrich_article не должен сохранять пустой список отдельно от None."""
    monkeypatch.setattr(ingestion_pipeline.settings, "ARTICLE_ENRICHMENT_ENABLED", True)
    monkeypatch.setattr(ingestion_pipeline, "extract_keywords", lambda text, limit: [])
    monkeypatch.setattr(ingestion_pipeline, "extract_entities", lambda text, limit: [])
    monkeypatch.setattr(ingestion_pipeline, "classify_topic", lambda text, title: None)

    keywords_result, entities_result, category = ingestion_pipeline._enrich_article("текст статьи", "заголовок")

    assert keywords_result is None
    assert entities_result is None
    assert category is None