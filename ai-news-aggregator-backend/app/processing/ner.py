"""
Извлечение именованных сущностей (люди, организации, места) из русского
текста статьи.

Раньше — эвристика по заглавным буквам (в процессе тестирования нашлись и
были исправлены баги в regex — смешанный регистр вроде "OpenAI",
кириллические акронимы вроде "США" не матчились). Заменено на spaCy с
предобученной русскоязычной моделью (ru_core_news_sm) — обученная модель, а
не самодельные regex-паттерны на заглавные буквы.

Статьи к этому моменту уже переведены на русский (см. app/translation.py),
поэтому нужна именно русскоязычная модель, не мультиязычная.
"""

from collections import Counter

from app.config.logging import logger
from app.config.settings import settings

# Метки spaCy -> наша схема PER/ORG/LOC/MISC. ru_core_news_sm/md размечены
# по PER/LOC/ORG напрямую, но на случай другой модели/версии (или английского
# текста, если вдруг сюда попадёт непереведённый фрагмент) — безопасный
# фолбэк на MISC для всего остального (например GPE/NORP/DATE/MONEY и т.п.,
# которые нам не нужны в этой колонке).
_LABEL_MAP = {
    "PER": "PER",
    "PERSON": "PER",
    "ORG": "ORG",
    "LOC": "LOC",
    "GPE": "LOC",
}

_nlp = None


def _get_nlp():
    global _nlp
    if _nlp is None:
        import spacy

        # Отключаем всё, что не нужно для NER (tagger/parser/lemmatizer) —
        # заметно быстрее на потоке статей, где нам нужны только сущности.
        _nlp = spacy.load(settings.SPACY_MODEL_NAME, disable=["tagger", "parser", "lemmatizer", "attribute_ruler"])
    return _nlp


def extract_entities_batch(texts: list[str | None], limit: int = 10) -> list[list[dict[str, str]] | None]:
    """
    Батч-версия: один проход spaCy nlp.pipe() по всей пачке текстов сразу,
    вместо N отдельных вызовов nlp(text) — pipe() заметно быстрее за счёт
    внутренней batched-обработки (тот же выигрыш, что и у
    extract_keywords_batch для KeyBERT). Возвращает список той же длины и
    порядка, что texts; None для пустых/слишком коротких элементов.
    """
    eligible = [(i, text[:5000]) for i, text in enumerate(texts) if text and len(text.strip()) >= 30]
    results: list[list[dict[str, str]] | None] = [None] * len(texts)
    if not eligible:
        return results

    indices, docs_text = zip(*eligible, strict=True)
    try:
        processed_docs = list(_get_nlp().pipe(docs_text, batch_size=settings.SPACY_PIPE_BATCH_SIZE))
    except Exception as exc:
        logger.warning(f"spaCy batch NER failed: {exc}")
        return results

    for idx, doc in zip(indices, processed_docs, strict=True):
        counts: Counter[tuple[str, str]] = Counter()
        for ent in doc.ents:
            span = ent.text.strip()
            if not span:
                continue
            entity_type = _LABEL_MAP.get(ent.label_, "MISC")
            counts[(span, entity_type)] += 1
        ranked = sorted(counts.items(), key=lambda item: item[1], reverse=True)
        results[idx] = [{"text": span, "type": entity_type} for (span, entity_type), _count in ranked[:limit]] or None
    return results


def extract_entities(text: str, limit: int = 10) -> list[dict[str, str]]:
    """
    Возвращает до ``limit`` уникальных сущностей вида {"text": ..., "type":
    "PER"|"ORG"|"LOC"|"MISC"}, отсортированных по числу упоминаний в тексте
    (по убыванию). Пустой список для пустого/слишком короткого текста, и
    если модель почему-то не загрузилась/упала — обогащение не должно
    ронять сохранение статьи.

    Тонкая обёртка над extract_entities_batch для одного текста — при
    обработке пачки статей (см. app.ingestion.pipeline._save_articles)
    используйте extract_entities_batch напрямую, не эту функцию в цикле.
    """
    return extract_entities_batch([text], limit=limit)[0] or []
