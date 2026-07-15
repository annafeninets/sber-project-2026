from typing import TypeVar

from sqlalchemy.orm import Session

T = TypeVar("T")


class BaseRepository:
    def __init__(self, db: Session):
        self.db = db

    def commit(self):
        self.db.commit()

    def get_by_id(self, model: type[T], id: int) -> T | None:
        """Получить запись по ID для любой модели."""
        return self.db.get(model, id)
