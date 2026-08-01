"""
Извлечение ключевых слов/словосочетаний из текста статьи.

Раньше — самодельный упрощённый RAKE. Заменено на KeyBERT: он строит
кандидатов через n-граммы, но ранжирует их по косинусной близости к
эмбеддингу всего документа, а не по графу совстречаемости слов — точнее и
меньше кода/эвристик на нашей стороне. KeyBERT переиспользует уже
загруженную BGE-M3 (app.processing.embeddings.embedding_model) — не грузит
свою модель, поэтому новая зависимость не тянет за собой лишний вес в
памяти процесса.
"""

from typing import Any, cast

from app.config.logging import logger
from app.processing.embeddings import embedding_model

# Компактный список стоп-слов для отсева кандидатов-фраз (передаётся в
# KeyBERT/CountVectorizer напрямую, не для собственной токенизации).
_STOPWORDS = frozenset(
    """
    и в во не что он на я с со как а то все она так его но да ты к у же вы за
    бы по только ее мне было вот от меня еще нет о из ему теперь когда даже
    ну вдруг ли если уже или ни быть был него до вас нибудь опять уж вам ведь
    там потом себя ничего ей может они тут где есть надо ней для мы тебя их
    чем была сам чтоб без будто чего раз тоже себе под будет ж тогда кто этот
    того потому этого какой совсем ним здесь этом один почти мой тем чтобы
    нее сейчас были куда зачем всех никогда можно при наконец два об другой
    хоть после над больше тот через эти нас про всего них какая много разве
    три эту моя впрочем хорошо свою этой перед иногда лучше чуть том нельзя
    такой им более всегда конечно всю между это эта этих также которые
    который которая которых которого которую как-то либо кроме также
    the a an is are was were be been being of to in on for with by from
    """.split()
)

_kw_model = None


def _get_kw_model():
    global _kw_model
    if _kw_model is None:
        from keybert import KeyBERT

        _kw_model = KeyBERT(model=embedding_model.get_sentence_transformer())
    return _kw_model


def extract_keywords_batch(texts: list[str | None], limit: int = 8) -> list[list[str] | None]:
    """
    Батч-версия: один вызов KeyBERT на всю пачку текстов сразу, вместо
    одного вызова на статью. KeyBERT сам эмбеддит документы и кандидатов
    заметно меньшим числом более крупных model-вызовов, чем N отдельных
    extract_keywords(text) — самый медленный последовательный участок
    discovery-цикла (обогащение перед сохранением статей).

    Возвращает список той же длины и порядка, что texts; None для
    пустых/слишком коротких элементов — как и extract_keywords для одного
    текста. Одна упавшая модель не должна ронять уже посчитанные для
    других вызовов результаты — но раз вызов один на всю пачку, при сбое
    результат для всей пачки — None (обогащение не должно ронять
    сохранение статей, см. _enrich_article/_save_articles).
    """
    eligible: list[tuple[int, str]] = [
        (i, text[:3000]) for i, text in enumerate(texts) if text and len(text.strip()) >= 30
    ]
    results: list[list[str] | None] = [None] * len(texts)
    if not eligible:
        return results

    # Индексы/тексты явно распакованы в отдельные типизированные списки (не
    # zip(*eligible)) — иначе статический анализатор теряет точный тип
    # elements и потом путается в перегрузке list.__setitem__ (int vs slice).
    indices: list[int] = [i for i, _ in eligible]
    docs: list[str] = [doc for _, doc in eligible]

    try:
        # У KeyBERT нет тайп-стабов — extract_keywords размечен как Any.
        raw_result: Any = _get_kw_model().extract_keywords(
            docs,
            keyphrase_ngram_range=(1, 3),
            stop_words=list(_STOPWORDS),
            top_n=limit,
            use_mmr=True,
            diversity=0.6,
        )
        # KeyBERT возвращает List[List[(phrase, score)]] для списка
        # документов на входе; для пачки из одного документа некоторые
        # версии отдают плоский List[(phrase, score)] — приводим к единому
        # виду, чтобы не потерять единственный результат. Явный cast: без
        # него статический анализатор (raw_result типа Any) путает форму
        # List[List[...]] с List[...] и решает, что где-то распаковывается
        # float вместо пары (phrase, score).
        batch_pairs: list[list[tuple[str, float]]]
        if raw_result and isinstance(raw_result[0], tuple):
            batch_pairs = [cast("list[tuple[str, float]]", raw_result)]
        else:
            batch_pairs = cast("list[list[tuple[str, float]]]", raw_result)

        # strict=True здесь внутри try намеренно: некоторые версии KeyBERT
        # в редких случаях могут вернуть список другой длины, чем docs.
        # Обогащение не должно ронять весь _save_articles/discovery-цикл —
        # при любом расхождении длины просто возвращаем None по всей
        # пачке, как и при прочих ошибках модели (см. except ниже).
        for idx, pairs in zip(indices, batch_pairs, strict=True):
            results[idx] = [phrase for phrase, _score in pairs] or None
    except Exception as exc:
        logger.warning(f"KeyBERT batch keyword extraction failed: {exc}")
        return [None] * len(texts)
    return results


def extract_keywords(text: str, limit: int = 8) -> list[str]:
    """
    Возвращает до ``limit`` ключевых слов/словосочетаний (1-3 слова),
    отсортированных по убыванию значимости. Пустой список для пустого/
    слишком короткого текста, и если сама модель почему-то упала —
    обогащение не должно ронять сохранение статьи.

    Тонкая обёртка над extract_keywords_batch для одного текста — при
    обработке пачки статей (см. app.ingestion.pipeline._save_articles)
    используйте extract_keywords_batch напрямую, не эту функцию в цикле.
    """
    return extract_keywords_batch([text], limit=limit)[0] or []
