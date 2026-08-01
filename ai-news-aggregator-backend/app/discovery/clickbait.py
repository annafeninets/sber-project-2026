"""
Дешёвые эвристики по заголовку — применяются на этапе discovery, до
скачивания полного текста. Два независимых сигнала:

- is_clickbait_title: сам заголовок выглядит как кликбейт (капслок,
  избыточная пунктуация, характерные обороты) — не зависит от источника.
- find_templated_domains: домен в одном прогоне приносит много статей с
  почти одинаковой структурой заголовка (паттерн вроде marketbeat.com —
  "X to release earnings on Tuesday" под разные компании разом).
"""

import re
from collections import defaultdict
from itertools import combinations

_EXCLAMATION_RUN = re.compile(r"!{2,}")
_QUESTION_RUN = re.compile(r"\?{2,}")

_CLICKBAIT_PHRASES = [
    re.compile(r"вы\s+не\s+повер[иы]те", re.IGNORECASE),
    re.compile(r"шок[а-я]*[:!]", re.IGNORECASE),
    re.compile(r"врачи\s+в\s+шоке", re.IGNORECASE),
    re.compile(r"это\s+(изменит|перевернёт)\s+(всё|вашу\s+жизнь)", re.IGNORECASE),
    re.compile(r"невероятно,?\s+но\s+факт", re.IGNORECASE),
    re.compile(r"что\s+было\s+дальше", re.IGNORECASE),
    re.compile(r"you\s+won'?t\s+believe", re.IGNORECASE),
    re.compile(r"\bshocking\b", re.IGNORECASE),
    re.compile(r"\bgone\s+(wrong|viral)\b", re.IGNORECASE),
    re.compile(r"this\s+one\s+(trick|weird)", re.IGNORECASE),
    re.compile(r"doctors\s+hate\s+(him|her|this)", re.IGNORECASE),
    re.compile(r"number\s+\d+\s+will\s+(shock|surprise)\s+you", re.IGNORECASE),
]

_WORD_RE = re.compile(r"[a-zA-Zа-яёА-ЯЁ0-9]+")


def _caps_ratio(title: str) -> float:
    letters = [c for c in title if c.isalpha()]
    if len(letters) < 8:
        return 0.0
    caps = sum(1 for c in letters if c.isupper())
    return caps / len(letters)


def is_clickbait_title(title: str | None) -> bool:
    """Дешёвая эвристика: избыточная пунктуация, капслок, характерные обороты."""
    if not title:
        return False
    if _EXCLAMATION_RUN.search(title) or _QUESTION_RUN.search(title):
        return True
    if any(pattern.search(title) for pattern in _CLICKBAIT_PHRASES):
        return True
    return _caps_ratio(title) > 0.7


def _title_shape(title: str) -> set[str]:
    """Множество слов заголовка длиннее 2 символов, в нижнем регистре — для сравнения структуры."""
    return {w for w in _WORD_RE.findall(title.lower()) if len(w) > 2}


def find_templated_domains(
    titles_by_domain: dict[str, list[str]],
    min_articles: int,
    min_similarity: float,
) -> set[str]:
    """
    Домены, чьи заголовки в этом прогоне похожи друг на друга по структуре
    (общая доля слов) выше min_similarity, при min_articles+ статьях с
    домена — сигнал шаблонного спам-агрегатора (типовые заголовки под разные
    сущности), а не совпадение по теме.
    """
    templated = set()
    for domain, titles in titles_by_domain.items():
        if len(titles) < min_articles:
            continue
        word_sets = [_title_shape(title) for title in titles]
        pairs = [(a, b) for a, b in combinations(word_sets, 2) if a and b]
        if not pairs:
            continue
        # Overlap coefficient (относительно меньшего множества), не Jaccard:
        # шаблонные заголовки обычно отличаются 1-2 словами (название
        # компании/дата), и на коротких заголовках Jaccard (через объединение)
        # излишне наказывает за эти различающиеся слова, даже когда весь
        # остальной "скелет" заголовка идентичен.
        similarities = [len(a & b) / min(len(a), len(b)) for a, b in pairs]
        if (sum(similarities) / len(similarities)) >= min_similarity:
            templated.add(domain)
    return templated


def group_titles_by_domain(articles: list[dict], domain_of) -> dict[str, list[str]]:
    grouped: dict[str, list[str]] = defaultdict(list)
    for article in articles:
        url = article.get("url")
        title = article.get("title")
        if not url or not title:
            continue
        grouped[domain_of(url)].append(title)
    return dict(grouped)
