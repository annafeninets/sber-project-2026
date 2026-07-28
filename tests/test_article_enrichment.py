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
    assert keywords.extract_keywords(None) == []  # type: ignore


def test_extract_keywords_swallows_model_errors(monkeypatch) -> None:
    class BrokenKeyBERT:
        def extract_keywords(self, *args, **kwargs):
            raise RuntimeError("model not loaded")

    monkeypatch.setattr(keywords, "_get_kw_model", lambda: BrokenKeyBERT())

    result = keywords.extract_keywords("Текст статьи достаточно длинный, чтобы пройти порог в тридцать символов")

    assert result == []


# --------------------------------------------------------------------------
# keywords.extract_keywords_batch — один вызов KeyBERT на всю пачку сразу,
# см. app.ingestion.pipeline._enrich_articles_batch.
# --------------------------------------------------------------------------


class FakeBatchKeyBERT:
    """Мимикрирует KeyBERT.extract_keywords(docs: list[str]) -> List[List[(phrase, score)]]."""

    def __init__(self, pairs_by_doc: dict[str, list]):
        self.pairs_by_doc = pairs_by_doc
        self.calls: list[tuple[list, dict]] = []

    def extract_keywords(self, docs, **kwargs):
        self.calls.append((docs, kwargs))
        return [self.pairs_by_doc.get(doc, []) for doc in docs]


def test_extract_keywords_batch_calls_the_model_once_for_the_whole_batch(monkeypatch) -> None:
    long_text_a = "Статья про искусственный интеллект и компанию OpenAI, достаточно длинная для проверки"
    long_text_b = "Другая статья про NVIDIA и производство видеокарт, тоже достаточно длинная"
    fake = FakeBatchKeyBERT(
        {
            long_text_a: [("искусственный интеллект", 0.82)],
            long_text_b: [("nvidia", 0.75)],
        }
    )
    monkeypatch.setattr(keywords, "_get_kw_model", lambda: fake)

    result = keywords.extract_keywords_batch([long_text_a, long_text_b], limit=3)

    assert result == [["искусственный интеллект"], ["nvidia"]]
    assert len(fake.calls) == 1  # один вызов модели на весь батч, не два
    assert fake.calls[0][1]["top_n"] == 3


def test_extract_keywords_batch_preserves_order_and_length_including_gaps(monkeypatch) -> None:
    """Короткие/пустые тексты не должны сдвигать результаты соседей — позиция в ответе должна совпадать с позицией на входе."""
    long_text = "Статья про искусственный интеллект и компанию OpenAI, достаточно длинная для проверки"
    fake = FakeBatchKeyBERT({long_text: [("ии", 0.9)]})
    monkeypatch.setattr(keywords, "_get_kw_model", lambda: fake)

    result = keywords.extract_keywords_batch(["коротко", long_text, "", None], limit=3)

    assert result == [None, ["ии"], None, None]


def test_extract_keywords_batch_returns_all_none_for_empty_or_all_short_input(monkeypatch) -> None:
    class ExplodingKeyBERT:
        def extract_keywords(self, *args, **kwargs):
            raise AssertionError("model must not be called when nothing is eligible")

    monkeypatch.setattr(keywords, "_get_kw_model", lambda: ExplodingKeyBERT())

    assert keywords.extract_keywords_batch([], limit=3) == []
    assert keywords.extract_keywords_batch(["коротко", None, ""], limit=3) == [None, None, None]


def test_extract_keywords_batch_swallows_model_errors_for_the_whole_batch(monkeypatch) -> None:
    class BrokenKeyBERT:
        def extract_keywords(self, *args, **kwargs):
            raise RuntimeError("model not loaded")

    monkeypatch.setattr(keywords, "_get_kw_model", lambda: BrokenKeyBERT())
    long_text = "Статья про искусственный интеллект и компанию OpenAI, достаточно длинная для проверки"

    result = keywords.extract_keywords_batch([long_text, long_text], limit=3)

    assert result == [None, None]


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

    def pipe(self, texts, batch_size=None):
        # Реальный spaCy .pipe() — генератор Doc в том же порядке, что и
        # texts. extract_entities теперь всегда идёт через
        # extract_entities_batch (см. app.processing.ner), даже для одного
        # текста — поэтому фейку тоже нужен этот метод, не только __call__.
        return (FakeDoc(self._ents) for _ in texts)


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

    result = ner.extract_entities("Текст статьи достаточно длинный, чтобы пройти порог в тридцать символов", limit=10)

    assert result[0] == {"text": "Сэм Альтман", "type": "PER"}  # встретился дважды -> первый по частоте
    assert {"text": "OpenAI", "type": "ORG"} in result
    assert {"text": "США", "type": "LOC"} in result  # GPE -> LOC по _LABEL_MAP


def test_extract_entities_returns_empty_for_short_or_missing_text() -> None:
    assert ner.extract_entities("коротко") == []
    assert ner.extract_entities(None) == []  # type: ignore


def test_extract_entities_swallows_model_errors(monkeypatch) -> None:
    class BrokenNLP:
        def __call__(self, text):
            raise RuntimeError("model not loaded")

    monkeypatch.setattr(ner, "_get_nlp", lambda: BrokenNLP())

    result = ner.extract_entities("Текст статьи достаточно длинный, чтобы пройти порог в тридцать символов")

    assert result == []


# --------------------------------------------------------------------------
# ner.extract_entities_batch — один проход spaCy nlp.pipe() по всей пачке
# сразу, см. app.ingestion.pipeline._enrich_articles_batch.
# --------------------------------------------------------------------------


class FakeBatchNLP:
    """Мимикрирует spaCy Language.pipe(texts) -> Iterator[Doc]."""

    def __init__(self, ents_by_text: dict[str, list]):
        self.ents_by_text = ents_by_text
        self.pipe_calls: list[tuple[tuple, int]] = []

    def pipe(self, texts, batch_size=None):
        texts = tuple(texts)
        self.pipe_calls.append((texts, batch_size))
        return (FakeDoc(self.ents_by_text.get(text, [])) for text in texts)


def test_extract_entities_batch_calls_pipe_once_for_the_whole_batch(monkeypatch) -> None:
    text_a = "Текст статьи достаточно длинный, чтобы пройти порог в тридцать символов, про OpenAI"
    text_b = "Другой текст, тоже достаточно длинный, чтобы пройти порог, про NVIDIA и видеокарты"
    fake_nlp = FakeBatchNLP(
        {
            text_a: [FakeEntity("OpenAI", "ORG")],
            text_b: [FakeEntity("NVIDIA", "ORG")],
        }
    )
    monkeypatch.setattr(ner, "_get_nlp", lambda: fake_nlp)

    result = ner.extract_entities_batch([text_a, text_b], limit=5)

    assert result == [[{"text": "OpenAI", "type": "ORG"}], [{"text": "NVIDIA", "type": "ORG"}]]
    assert len(fake_nlp.pipe_calls) == 1  # один вызов pipe() на весь батч, не два


def test_extract_entities_batch_preserves_order_and_length_including_gaps(monkeypatch) -> None:
    text = "Текст статьи достаточно длинный, чтобы пройти порог в тридцать символов, про OpenAI"
    fake_nlp = FakeBatchNLP({text: [FakeEntity("OpenAI", "ORG")]})
    monkeypatch.setattr(ner, "_get_nlp", lambda: fake_nlp)

    result = ner.extract_entities_batch(["коротко", text, "", None], limit=5)

    assert result == [None, [{"text": "OpenAI", "type": "ORG"}], None, None]


def test_extract_entities_batch_returns_all_none_for_empty_or_all_short_input(monkeypatch) -> None:
    class ExplodingNLP:
        def pipe(self, *args, **kwargs):
            raise AssertionError("model must not be called when nothing is eligible")

    monkeypatch.setattr(ner, "_get_nlp", lambda: ExplodingNLP())

    assert ner.extract_entities_batch([], limit=5) == []
    assert ner.extract_entities_batch(["коротко", None, ""], limit=5) == [None, None, None]


def test_extract_entities_batch_swallows_model_errors_for_the_whole_batch(monkeypatch) -> None:
    class BrokenNLP:
        def pipe(self, *args, **kwargs):
            raise RuntimeError("model not loaded")

    monkeypatch.setattr(ner, "_get_nlp", lambda: BrokenNLP())
    text = "Текст статьи достаточно длинный, чтобы пройти порог в тридцать символов, про OpenAI"

    result = ner.extract_entities_batch([text, text], limit=5)

    assert result == [None, None]


# --------------------------------------------------------------------------
# app.ingestion.pipeline._enrich_article
# --------------------------------------------------------------------------


def test_enrich_article_calls_both_steps_when_enabled(monkeypatch) -> None:
    monkeypatch.setattr(ingestion_pipeline.settings, "ARTICLE_ENRICHMENT_ENABLED", True)
    monkeypatch.setattr(ingestion_pipeline.settings, "KEYWORDS_PER_ARTICLE", 5)
    monkeypatch.setattr(ingestion_pipeline.settings, "ENTITIES_PER_ARTICLE", 7)
    monkeypatch.setattr(
        ingestion_pipeline, "extract_keywords", lambda text, limit: ["ии", "openai"] if limit == 5 else []
    )
    monkeypatch.setattr(
        ingestion_pipeline,
        "extract_entities",
        lambda text, limit: [{"text": "OpenAI", "type": "ORG"}] if limit == 7 else [],
    )

    keywords_result, entities_result = ingestion_pipeline._enrich_article("текст статьи", "заголовок")

    assert keywords_result == ["ии", "openai"]
    assert entities_result == [{"text": "OpenAI", "type": "ORG"}]


def test_enrich_article_skips_when_disabled(monkeypatch) -> None:
    monkeypatch.setattr(ingestion_pipeline.settings, "ARTICLE_ENRICHMENT_ENABLED", False)
    calls = []
    monkeypatch.setattr(ingestion_pipeline, "extract_keywords", lambda *a, **kw: calls.append("keywords"))
    monkeypatch.setattr(ingestion_pipeline, "extract_entities", lambda *a, **kw: calls.append("entities"))

    result = ingestion_pipeline._enrich_article("текст статьи", "заголовок")

    assert result == (None, None)
    assert calls == []


def test_enrich_article_skips_when_text_is_empty(monkeypatch) -> None:
    monkeypatch.setattr(ingestion_pipeline.settings, "ARTICLE_ENRICHMENT_ENABLED", True)
    calls = []
    monkeypatch.setattr(ingestion_pipeline, "extract_keywords", lambda *a, **kw: calls.append("keywords"))

    result = ingestion_pipeline._enrich_article(None, "заголовок")

    assert result == (None, None)
    assert calls == []


def test_enrich_article_normalizes_empty_lists_to_none(monkeypatch) -> None:
    """extract_keywords/extract_entities возвращают [] на пустой/непригодный текст - _enrich_article не должен сохранять пустой список отдельно от None."""
    monkeypatch.setattr(ingestion_pipeline.settings, "ARTICLE_ENRICHMENT_ENABLED", True)
    monkeypatch.setattr(ingestion_pipeline, "extract_keywords", lambda text, limit: [])
    monkeypatch.setattr(ingestion_pipeline, "extract_entities", lambda text, limit: [])

    keywords_result, entities_result = ingestion_pipeline._enrich_article("текст статьи", "заголовок")

    assert keywords_result is None
    assert entities_result is None


# --------------------------------------------------------------------------
# app.ingestion.pipeline._enrich_articles_batch — используется _save_articles
# вместо _enrich_article в цикле: один вызов на всю пачку статей разом.
# --------------------------------------------------------------------------


def test_enrich_articles_batch_calls_the_batch_functions_once_with_all_texts(monkeypatch) -> None:
    monkeypatch.setattr(ingestion_pipeline.settings, "ARTICLE_ENRICHMENT_ENABLED", True)
    monkeypatch.setattr(ingestion_pipeline.settings, "KEYWORDS_PER_ARTICLE", 5)
    monkeypatch.setattr(ingestion_pipeline.settings, "ENTITIES_PER_ARTICLE", 7)
    keyword_calls = []
    entity_calls = []
    monkeypatch.setattr(
        ingestion_pipeline,
        "extract_keywords_batch",
        lambda texts, limit: keyword_calls.append((texts, limit)) or [["ии"], ["nvidia"]],
    )
    monkeypatch.setattr(
        ingestion_pipeline,
        "extract_entities_batch",
        lambda texts, limit: entity_calls.append((texts, limit)) or [[{"text": "OpenAI", "type": "ORG"}], None],
    )

    keywords_result, entities_result = ingestion_pipeline._enrich_articles_batch(["текст 1", "текст 2"])

    assert keywords_result == [["ии"], ["nvidia"]]
    assert entities_result == [[{"text": "OpenAI", "type": "ORG"}], None]
    assert keyword_calls == [(["текст 1", "текст 2"], 5)]  # один вызов на весь батч
    assert entity_calls == [(["текст 1", "текст 2"], 7)]


def test_enrich_articles_batch_skips_the_model_entirely_when_disabled(monkeypatch) -> None:
    monkeypatch.setattr(ingestion_pipeline.settings, "ARTICLE_ENRICHMENT_ENABLED", False)
    calls = []
    monkeypatch.setattr(ingestion_pipeline, "extract_keywords_batch", lambda *a, **kw: calls.append("keywords"))
    monkeypatch.setattr(ingestion_pipeline, "extract_entities_batch", lambda *a, **kw: calls.append("entities"))

    keywords_result, entities_result = ingestion_pipeline._enrich_articles_batch(["текст 1", "текст 2"])

    assert keywords_result == [None, None]
    assert entities_result == [None, None]
    assert calls == []


def test_save_articles_assigns_enrichment_by_position_and_skips_duplicates(monkeypatch) -> None:
    """
    Регресс: раз обогащение теперь считается одним батчем перед циклом, а не
    внутри него, результат должен попасть именно на "свою" статью по
    позиции — в том числе когда одна из статей по дороге пропускается как
    дубликат.
    """
    from contextlib import nullcontext

    monkeypatch.setattr(ingestion_pipeline.settings, "ARTICLE_ENRICHMENT_ENABLED", True)
    monkeypatch.setattr(ingestion_pipeline, "extract_keywords_batch", lambda texts, limit: [["раз"], ["два"], ["три"]])
    monkeypatch.setattr(ingestion_pipeline, "extract_entities_batch", lambda texts, limit: [None, None, None])

    saved: list = []

    class FakeRepository:
        def __init__(self, db):
            pass

        def get_by_url(self, url):
            return url == "https://example.com/2"  # вторая статья — уже существующий URL, дубликат

        def get_by_hash(self, content_hash):
            return False

        def commit(self):
            pass

    class FakeDb:
        def add(self, obj):
            saved.append(obj)

        def refresh(self, obj):
            obj.id = len(saved)

        def rollback(self):
            pass

    monkeypatch.setattr(ingestion_pipeline, "get_db", lambda: nullcontext(FakeDb()))
    monkeypatch.setattr(ingestion_pipeline, "ArticleRepository", FakeRepository)
    monkeypatch.setattr(ingestion_pipeline.redis_client, "cache_url", lambda url: None)

    articles = [
        {
            "url": "https://example.com/1",
            "text": "текст первой статьи, достаточно длинный для теста",
            "title": "Первая",
        },
        {
            "url": "https://example.com/2",
            "text": "текст второй статьи, достаточно длинный для теста",
            "title": "Вторая",
        },
        {
            "url": "https://example.com/3",
            "text": "текст третьей статьи, достаточно длинный для теста",
            "title": "Третья",
        },
    ]
    processed: list = []

    ingestion_pipeline._save_articles(articles, processed, None, None, progress_start=0, progress_span=100)

    assert [a.url for a in saved] == ["https://example.com/1", "https://example.com/3"]
    assert saved[0].keywords == ["раз"]  # первая статья -> первый элемент батча
    assert saved[1].keywords == ["три"]  # третья статья (вторая пропущена) -> третий элемент батча, не второй
