"""
Сквозной story-tracking: сверка нового кластера статей с уже существующими
Story по схожести эмбеддингов, до создания новой записи.

Для каждого нового кластера считается centroid (усреднённый и повторно нормализованный вектор эмбеддингов
его статей), который сравнивается по косинусной близости с centroid'ами
недавно обновлявшихся Story. Если находится достаточно похожая — кластер
считается продолжением этой Story, а не новым событием.
"""

import numpy as np

from app.core.models import Story


def _normalize(vector: np.ndarray) -> np.ndarray:
    norm = np.linalg.norm(vector)
    if norm == 0:
        return vector
    return vector / norm


def compute_centroid(embeddings: list[list[float]]) -> list[float] | None:
    """Усреднённый нормализованный вектор набора эмбеддингов, либо None, если пусто."""
    if not embeddings:
        return None
    matrix = np.array(embeddings, dtype=float)
    centroid = _normalize(matrix.mean(axis=0))
    return centroid.tolist()


def merge_centroid(
    existing_centroid: list[float] | None,
    existing_count: int,
    new_embeddings: list[list[float]],
) -> tuple[list[float], int]:
    """
    Инкрементально пересчитывает centroid существующей Story при добавлении
    новых статей — как взвешенное скользящее среднее, без повторного
    обращения за эмбеддингами уже сохранённых в истории статей.
    """
    if not new_embeddings:
        if existing_centroid is None:
            raise ValueError("Cannot merge an empty centroid with no new embeddings")
        return existing_centroid, existing_count

    new_sum = np.array(new_embeddings, dtype=float).sum(axis=0)
    if existing_centroid is None or existing_count <= 0:
        merged = new_sum
        total_count = len(new_embeddings)
    else:
        weighted_existing = np.array(existing_centroid, dtype=float) * existing_count
        merged = weighted_existing + new_sum
        total_count = existing_count + len(new_embeddings)

    merged = _normalize(merged / total_count)
    return merged.tolist(), total_count


def cosine_similarity(a: list[float], b: list[float]) -> float:
    va = np.array(a, dtype=float)
    vb = np.array(b, dtype=float)
    denom = np.linalg.norm(va) * np.linalg.norm(vb)
    if denom == 0:
        return 0.0
    return float(np.dot(va, vb) / denom)


def find_matching_story(
    candidates: list[Story],
    centroid: list[float],
    similarity_threshold: float,
) -> Story | None:
    """
    Среди кандидатов (уже отфильтрованных по недавней активности на уровне
    репозитория) возвращает историю с максимальной косинусной близостью
    centroid'а, если она не ниже similarity_threshold — иначе None (кластер
    станет новой Story).
    """
    best_story: Story | None = None
    best_score = similarity_threshold
    for story in candidates:
        if not story.centroid_embedding:
            continue
        score = cosine_similarity(centroid, story.centroid_embedding)
        if score >= best_score:
            best_score = score
            best_story = story
    return best_story
