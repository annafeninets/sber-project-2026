"""
Автоматическая рубрикация статьи по фиксированному небольшому таксону
категорий.
жанровая категория текста ("Технологии", "Политика" и т.п.), близкой к тому,
что в новостных агрегаторах называют разделами/рубриками.

Подход — zero-shot классификация через уже загруженную эмбеддинг-модель:
каждой категории соответствует эмбеддинг короткого
описания-затравки, и статья относится к категории с максимальной косинусной
близостью. Не требует ни обучения, ни новой зависимости — модель и так уже в
памяти процесса ради embeddings.py/поиска/кластеризации.
"""

from app.config.logging import logger
from app.config.settings import settings
from app.processing.embeddings import embedding_model

# Затравки — короткое описание её типичного содержания.
CATEGORY_SEEDS: dict[str, str] = {
    "technology": "технологии, искусственный интеллект, гаджеты, IT-компании, software, стартапы",
    "politics": "политика, выборы, правительство, законы, международные отношения, санкции",
    "business": "бизнес, экономика, финансы, рынки, компании, инвестиции, курс валют",
    "science": "наука, исследования, космос, медицина, открытия, учёные",
    "sports": "спорт, футбол, олимпиада, чемпионат, спортсмены, матч",
    "culture": "культура, кино, музыка, искусство, литература, шоу-бизнес",
    "society": "общество, происшествия, преступления, чрезвычайные ситуации, суд",
}

_category_embeddings: dict[str, list[float]] | None = None


def _get_category_embeddings() -> dict[str, list[float]]:
    global _category_embeddings
    if _category_embeddings is None:
        labels = list(CATEGORY_SEEDS.keys())
        vectors = embedding_model.get_embeddings([CATEGORY_SEEDS[label] for label in labels])
        _category_embeddings = dict(zip(labels, vectors, strict=True))
    return _category_embeddings


def classify_topic(text: str, title: str = "") -> str | None:
    """
    Возвращает ключ категории из CATEGORY_SEEDS с максимальной косинусной
    близостью к тексту статьи, либо None, если текст пуст/слишком короткий,
    ни одна категория не набрала settings.TOPIC_CLASSIFICATION_MIN_SIMILARITY,
    или сама модель эмбеддингов упала — рубрикация не должна ронять
    сохранение статьи (см. try/except ниже, аналогично keywords.py/ner.py).
    """
    if not settings.TOPIC_CLASSIFICATION_ENABLED:
        return None

    sample = f"{title}. {text}".strip(". ") if title else text
    if not sample or len(sample.strip()) < 30:
        return None

    try:
        article_vector = embedding_model.get_embedding(sample[:1000])
        category_vectors = _get_category_embeddings()
    except Exception as exc:
        logger.warning(f"Topic classification failed: {exc}")
        return None

    best_label: str | None = None
    best_score = settings.TOPIC_CLASSIFICATION_MIN_SIMILARITY
    for label, vector in category_vectors.items():
        # Оба вектора уже L2-нормализованы EmbeddingModel (normalize_embeddings=True),
        # поэтому косинусная близость — это просто скалярное произведение.
        score = sum(a * b for a, b in zip(article_vector, vector, strict=True))
        if score >= best_score:
            best_score = score
            best_label = label

    return best_label