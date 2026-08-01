"""
Мульти-лейбл разметка Story фиксированным справочником canonical_topics —
отдельно от app.processing.topics (тот даёт одну "рубрику" статье, вроде
раздела в газете). Здесь одна Story может получить сразу несколько тегов
("Technology" + "AI"), которые показываются в карточке AI Feed и служат
фильтром персонализации.

Тот же приём, что и в app.processing.topics: zero-shot через уже
загруженную BGE-M3, эмбеддинг затравки на тему сравнивается по косинусной
близости с эмбеддингом Story. Отличие — здесь берутся все темы выше порога,
а не только одна лучшая.
"""

from app.config.logging import logger
from app.config.settings import settings
from app.processing.embeddings import embedding_model

# Затравки для справочника из 20 тем — по одной короткой фразе-описанию на
# тему, чтобы zero-shot имел за что зацепиться помимо голого названия.
CANONICAL_TOPIC_SEEDS: dict[str, str] = {
    "technology": "технологии, IT-компании, гаджеты, программное обеспечение, стартапы",
    "ai": "искусственный интеллект, машинное обучение, нейросети, языковые модели, генеративный ИИ",
    "cybersecurity": "кибербезопасность, хакеры, утечки данных, взломы, уязвимости, вирусы",
    "science": "наука, научные исследования, открытия, учёные, эксперименты",
    "medicine": "медицина, здравоохранение, болезни, лечение, вакцины, врачи",
    "business": "бизнес, компании, корпорации, менеджмент, сделки, слияния",
    "finance": "финансы, банки, инвестиции, фондовый рынок, акции",
    "cryptocurrency": "криптовалюта, биткоин, блокчейн, майнинг, крипторынок",
    "politics": "политика, выборы, правительство, парламент, законы",
    "war": "война, военный конфликт, армия, боевые действия, оружие",
    "economy": "экономика, ВВП, инфляция, безработица, торговля",
    "climate": "климат, глобальное потепление, выбросы CO2, климатический кризис",
    "environment": "экология, окружающая среда, загрязнение, охрана природы",
    "sport": "спорт, футбол, олимпиада, чемпионат, спортсмены",
    "entertainment": "развлечения, кино, музыка, шоу-бизнес, знаменитости",
    "gaming": "видеоигры, киберспорт, игровая индустрия, консоли",
    "education": "образование, школы, университеты, студенты, учебные программы",
    "transport": "транспорт, автомобили, авиация, железные дороги, логистика",
    "space": "космос, космические полёты, спутники, ракеты, NASA, SpaceX",
    "energy": "энергетика, нефть, газ, возобновляемая энергия, электростанции",
}

_topic_embeddings: dict[str, list[float]] | None = None


def _get_topic_embeddings() -> dict[str, list[float]]:
    global _topic_embeddings
    if _topic_embeddings is None:
        labels = list(CANONICAL_TOPIC_SEEDS.keys())
        vectors = embedding_model.get_embeddings([CANONICAL_TOPIC_SEEDS[label] for label in labels])
        _topic_embeddings = dict(zip(labels, vectors, strict=True))
    return _topic_embeddings


def classify_story_topics(text: str, title: str = "") -> list[tuple[str, float]]:
    """
    Возвращает список (slug, similarity) для всех тем из CANONICAL_TOPIC_SEEDS,
    набравших не меньше settings.STORY_TOPIC_MIN_SIMILARITY, по убыванию
    похожести, не длиннее settings.STORY_TOPIC_MAX_LABELS. Пустой список для
    пустого/короткого текста, при выключенной настройке или если модель
    эмбеддингов упала — разметка не должна ронять сохранение Story.
    """
    if not settings.STORY_TOPIC_TAGGING_ENABLED:
        return []

    sample = f"{title}. {text}".strip(". ") if title else text
    if not sample or len(sample.strip()) < 30:
        return []

    try:
        story_vector = embedding_model.get_embedding(sample[:2000])
        topic_vectors = _get_topic_embeddings()
    except Exception as exc:
        logger.warning(f"Story topic tagging failed: {exc}")
        return []

    scored = []
    for slug, vector in topic_vectors.items():
        # Оба вектора уже L2-нормализованы EmbeddingModel, косинусная
        # близость — скалярное произведение.
        similarity = sum(a * b for a, b in zip(story_vector, vector, strict=True))
        if similarity >= settings.STORY_TOPIC_MIN_SIMILARITY:
            scored.append((slug, similarity))

    scored.sort(key=lambda item: item[1], reverse=True)
    return scored[: settings.STORY_TOPIC_MAX_LABELS]
