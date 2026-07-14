from sqlalchemy.orm import Session
from typing import Optional, TypeVar, Type

T = TypeVar('T')

class BaseRepository:
    def __init__(self, db: Session):
        self.db = db

    def commit(self):
        self.db.commit()
    
    def get_by_id(self, model: Type[T], id: int) -> Optional[T]:
        """Получить запись по ID для любой модели."""
        return self.db.get(model, id)