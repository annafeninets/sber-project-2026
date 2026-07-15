import numpy as np
from sklearn.cluster import DBSCAN

from app.config.logging import logger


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

        clustering = DBSCAN(eps=self.eps, min_samples=self.min_samples, metric="cosine").fit(X)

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


story_builder = StoryBuilder()
