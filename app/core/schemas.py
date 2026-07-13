from pydantic import BaseModel, HttpUrl
from datetime import datetime
from typing import List, Optional

class ArticleBase(BaseModel):
    url: HttpUrl
    title: str
    content: Optional[str] = None
    summary: Optional[str] = None
    language: Optional[str] = None
    authors: Optional[List[str]] = None
    published_date: Optional[datetime] = None
    source: Optional[str] = None
    hash: Optional[str] = None

class ArticleCreate(ArticleBase):
    pass

class ArticleResponse(ArticleBase):
    id: int
    created_at: datetime
    updated_at: datetime

    class Config:
        from_attributes = True

class StoryBase(BaseModel):
    title: str
    summary: Optional[str] = None
    topic: Optional[str] = None
    cluster_id: str

class StoryResponse(StoryBase):
    id: int
    created_at: datetime
    articles: List[ArticleResponse] = []

    class Config:
        from_attributes = True


class TopicCreate(BaseModel):
    query: str
    label: Optional[str] = None
    language: Optional[str] = None
    is_system: bool = False


class TopicResponse(BaseModel):
    id: int
    query: str
    label: Optional[str] = None
    language: Optional[str] = None
    is_system: bool
    is_active: bool
    created_at: datetime
    last_run_at: Optional[datetime] = None

    class Config:
        from_attributes = True


class UserCreate(BaseModel):
    email: str


class UserResponse(BaseModel):
    id: int
    email: str
    created_at: datetime

    class Config:
        from_attributes = True