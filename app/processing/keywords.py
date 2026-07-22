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


def extract_keywords(text: str, limit: int = 8) -> list[str]:
    """
    Возвращает до ``limit`` ключевых слов/словосочетаний (1-3 слова),
    отсортированных по убыванию значимости. Пустой список для пустого/
    слишком короткого текста, и если сама модель почему-то упала —
    обогащение не должно ронять сохранение статьи.
    """
    if not text or len(text.strip()) < 30:
        return []

    try:
        pairs = _get_kw_model().extract_keywords(
            text[:3000],
            keyphrase_ngram_range=(1, 3),
            stop_words=list(_STOPWORDS),
            top_n=limit,
            use_mmr=True,
            diversity=0.6,
        )
    except Exception as exc:
        logger.warning(f"KeyBERT keyword extraction failed: {exc}")
        return []

    return [phrase for phrase, _score in pairs] # type: ignore