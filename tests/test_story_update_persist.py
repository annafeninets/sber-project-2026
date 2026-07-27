from contextlib import nullcontext
from types import SimpleNamespace

from app import pipeline


class FakeStoryRepositoryBase:
    """Общая часть fake-репозитория для обоих сценариев ниже."""

    def __init__(self, db):
        self.already_linked: set[tuple[int, int]] = set()

    def has_article(self, story_id, article_id):
        return (story_id, article_id) in self.already_linked

    def get_linked_article_ids(self, story_id, article_ids):
        return {article_id for article_id in article_ids if (story_id, article_id) in self.already_linked}

    def add_article_to_story(self, story_id, article_id):
        self.already_linked.add((story_id, article_id))

    def add_articles_to_story(self, story_id, article_ids):
        for article_id in article_ids:
            self.already_linked.add((story_id, article_id))

    def find_similar(self, centroid, topic_id):
        return None

    def get_open_update(self, story_id):
        # По умолчанию — нет незакрытого (непрочитанного) батча, значит
        # _persist_stories должен пойти по пути create_update. Тест на
        # накопление в открытый батч переопределяет этот метод отдельно.
        return None


def test_persist_stories_creates_one_update_covering_all_articles_of_a_brand_new_story(monkeypatch) -> None:
    created_updates: list[tuple[int, list[int]]] = []
    created_story = SimpleNamespace(
        id=99, 
        article_count=0, 
        centroid_embedding=None, 
        centroid=None,
        title="Новое событие"
    )

    class FakeStoryRepository(FakeStoryRepositoryBase):
        def list_recent_with_centroid(self, updated_after, topic_id):
            return []  # нет ни одной существующей истории для сравнения

        def create(self, story_data):
            return created_story

        def set_centroid(self, story, centroid, article_count):
            story.centroid_embedding = centroid
            story.article_count = article_count

        def update_centroid(self, story, centroid, article_count):
            raise AssertionError("a brand-new story must not go through update_centroid")

        def create_update(self, story_id, article_ids):
            created_updates.append((story_id, list(article_ids)))
            return SimpleNamespace(id=1, story_id=story_id)

    monkeypatch.setattr(pipeline, "StoryRepository", FakeStoryRepository)
    monkeypatch.setattr(pipeline, "get_db", lambda: nullcontext(object()))

    stories = [
        {
            "title": "Новое событие",
            "articles": [
                {"id": 1, "embedding": [1.0, 0.0]},
                {"id": 2, "embedding": [0.9, 0.1]},
            ],
        }
    ]

    saved_ids = pipeline._persist_stories(stories)

    assert saved_ids == [99]
    # Один батч, содержащий ОБЕ статьи нового кластера — это первое
    # обновление свежесозданной Story.
    assert created_updates == [(99, [1, 2])]


def test_persist_stories_creates_update_only_for_newly_linked_articles_on_merge(monkeypatch) -> None:
    created_updates: list[tuple[int, list[int]]] = []
    # Уже существующая история: статья id=1 была привязана в ПРЕДЫДУЩЕМ
    # прогоне; новый прогон приносит статью id=3 про то же событие.
    existing_story = SimpleNamespace(
        id=5, 
        article_count=1, 
        centroid_embedding=[1.0, 0.0], 
        centroid=[1.0, 0.0],
        title="Продолжение события"  # Add title attribute
    )

    class FakeStoryRepository(FakeStoryRepositoryBase):
        def __init__(self, db):
            super().__init__(db)
            self.already_linked = {(5, 1)}

        def list_recent_with_centroid(self, updated_after, topic_id):
            return [existing_story]

        def create(self, story_data):
            raise AssertionError("a matched, continuing story must not be re-created")

        def set_centroid(self, story, centroid, article_count):
            raise AssertionError("an existing story must go through update_centroid, not set_centroid")

        def update_centroid(self, story, centroid, article_count):
            story.centroid_embedding = centroid
            story.article_count = article_count

        def create_update(self, story_id, article_ids):
            created_updates.append((story_id, list(article_ids)))
            return SimpleNamespace(id=2, story_id=story_id)

    monkeypatch.setattr(pipeline, "StoryRepository", FakeStoryRepository)
    monkeypatch.setattr(pipeline, "get_db", lambda: nullcontext(object()))

    stories = [
        {
            "title": "Продолжение события",
            "articles": [
                {"id": 1, "embedding": [1.0, 0.0]},  # уже была в истории
                {"id": 3, "embedding": [0.95, 0.05]},  # новая статья про то же событие
            ],
        }
    ]

    saved_ids = pipeline._persist_stories(stories)

    assert saved_ids == [5]
    # Батч содержит ТОЛЬКО новую статью (id=3) — не пересобранный список всех
    # статей истории целиком. Именно это отличает новое, ранее не прочитанное
    # обновление от того, что пользователь уже видел.
    assert created_updates == [(5, [3])]


def test_persist_stories_does_not_create_an_update_when_nothing_new_is_linked(monkeypatch) -> None:
    """Повторный прогон, находящий те же самые статьи, не должен плодить пустые обновления."""
    existing_story = SimpleNamespace(
        id=5, 
        article_count=1, 
        centroid_embedding=[1.0, 0.0], 
        centroid=[1.0, 0.0],
        title="Событие"  # Add title attribute
    )
    create_update_calls: list[tuple[int, list[int]]] = []

    class FakeStoryRepository(FakeStoryRepositoryBase):
        def __init__(self, db):
            super().__init__(db)
            self.already_linked = {(5, 1)}

        def list_recent_with_centroid(self, updated_after, topic_id):
            return [existing_story]

        def update_centroid(self, story, centroid, article_count):
            story.centroid_embedding = centroid
            story.article_count = article_count

        def create_update(self, story_id, article_ids):
            create_update_calls.append((story_id, list(article_ids)))
            return SimpleNamespace(id=99, story_id=story_id)

    monkeypatch.setattr(pipeline, "StoryRepository", FakeStoryRepository)
    monkeypatch.setattr(pipeline, "get_db", lambda: nullcontext(object()))

    stories = [{"title": "Событие", "articles": [{"id": 1, "embedding": [1.0, 0.0]}]}]

    saved_ids = pipeline._persist_stories(stories)

    assert saved_ids == [5]
    assert create_update_calls == []


def test_persist_stories_appends_to_open_unread_update_instead_of_creating_a_new_one(monkeypatch) -> None:
    """
    Если последний батч этой Story ещё никто не прочитал, новая статья из
    очередного прогона должна доливаться в него (append_to_update), а не
    заводить параллельное новое обновление — иначе list_latest_unread_updates
    (которая показывает только одно, самое свежее, обновление на Story)
    молча потеряла бы более раннее непрочитанное обновление.
    """
    existing_story = SimpleNamespace(
        id=5,
        article_count=1,
        centroid_embedding=[1.0, 0.0],
        centroid=[1.0, 0.0],
        title="Продолжение события",
    )
    open_update = SimpleNamespace(id=42, story_id=5)
    create_update_calls: list[tuple[int, list[int]]] = []
    append_calls: list[tuple[int, list[int]]] = []

    class FakeStoryRepository(FakeStoryRepositoryBase):
        def __init__(self, db):
            super().__init__(db)
            self.already_linked = {(5, 1)}

        def list_recent_with_centroid(self, updated_after, topic_id):
            return [existing_story]

        def update_centroid(self, story, centroid, article_count):
            story.centroid_embedding = centroid
            story.article_count = article_count

        def get_open_update(self, story_id):
            return open_update if story_id == 5 else None

        def append_to_update(self, update, article_ids):
            append_calls.append((update.id, list(article_ids)))

        def create_update(self, story_id, article_ids):
            create_update_calls.append((story_id, list(article_ids)))
            return SimpleNamespace(id=99, story_id=story_id)

    monkeypatch.setattr(pipeline, "StoryRepository", FakeStoryRepository)
    monkeypatch.setattr(pipeline, "get_db", lambda: nullcontext(object()))

    stories = [
        {
            "title": "Продолжение события",
            "articles": [
                {"id": 1, "embedding": [1.0, 0.0]},  # уже была в истории
                {"id": 4, "embedding": [0.95, 0.05]},  # новая статья про то же событие
            ],
        }
    ]

    saved_ids = pipeline._persist_stories(stories)

    assert saved_ids == [5]
    assert append_calls == [(42, [4])]
    assert create_update_calls == []