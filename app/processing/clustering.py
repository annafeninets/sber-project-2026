from datetime import datetime, timedelta

import numpy as np
from sklearn.cluster import DBSCAN
from sklearn.metrics import pairwise_distances

from app.config.logging import logger
from app.config.settings import settings

# Гарантированно больше self.eps — DBSCAN никогда не сочтёт такую пару
# "соседями", независимо от похожести эмбеддингов.
_TIME_GATE_DISTANCE = 1000.0


def _coerce_datetime(value) -> datetime | None:
    """Статьи приходят из ingestion с published_date то строкой, то datetime, то None."""
    if value is None or isinstance(value, datetime):
        return value
    if not isinstance(value, str):
        return None
    try:
        return datetime.fromisoformat(value.strip().replace("Z", "+00:00")).replace(tzinfo=None)
    except ValueError:
        return None


class StoryBuilder:
    def __init__(self):
        self.eps = 0.32
        self.min_samples = 2

    def build_stories(self, articles: list[dict]) -> list[dict]:
        if len(articles) < 2:
            return [{"title": a.get("title", "Single"), "articles": [a]} for a in articles]

        vector_articles = [a for a in articles if "embedding" in a]
        if not vector_articles:
            return []

        X = np.array([article["embedding"] for article in vector_articles])
        distance_matrix = pairwise_distances(X, metric="cosine")
        self._apply_time_gate(distance_matrix, vector_articles)

        clustering = DBSCAN(eps=self.eps, min_samples=self.min_samples, metric="precomputed").fit(distance_matrix)

        stories = {}
        for idx, label in enumerate(clustering.labels_):
            if label == -1:
                label = f"singleton_{idx}"
            if label not in stories:
                stories[label] = []
            stories[label].append(vector_articles[idx])

        result = []
        for label, cluster in stories.items():
            result.append(
                {
                    "story_id": str(label),
                    "title": cluster[0].get("title", "Untitled Story"),
                    "articles": cluster,
                    "size": len(cluster),
                }
            )

        logger.info(f"Built {len(result)} stories from {len(articles)} articles")
        return result

    def _apply_time_gate(self, distance_matrix: np.ndarray, articles: list[dict]) -> None:
        """
        Не даёт DBSCAN объединить в одну историю статьи, между датами публикации
        которых больше settings.STORY_CLUSTER_MAX_TIME_GAP_HOURS — какими бы
        похожими ни были их эмбеддинги.

        Если хотя бы у одной из двух статей нет даты публикации (не удалось
        извлечь при скрапинге) — временное ограничение к этой паре не
        применяется: нет оснований считать их разными событиями только из-за
        того, что метаданные не извлеклись, пусть решает чистая семантика.
        """
        max_gap = timedelta(hours=settings.STORY_CLUSTER_MAX_TIME_GAP_HOURS)
        published = [_coerce_datetime(a.get("published_date")) for a in articles]

        n = len(articles)
        gated_pairs = 0
        for i in range(n):
            dt_i = published[i]
            if dt_i is None:
                continue
            for j in range(i + 1, n):
                dt_j = published[j]
                if dt_j is None:
                    continue
                if abs(dt_i - dt_j) > max_gap:
                    distance_matrix[i, j] = _TIME_GATE_DISTANCE
                    distance_matrix[j, i] = _TIME_GATE_DISTANCE
                    gated_pairs += 1

        if gated_pairs:
            logger.debug(
                f"Time-gated {gated_pairs} article pairs "
                f"(> {settings.STORY_CLUSTER_MAX_TIME_GAP_HOURS}h apart) out of possible clustering"
            )


story_builder = StoryBuilder()
