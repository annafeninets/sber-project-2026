from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field, HttpUrl


class ArticleBase(BaseModel):
    url: HttpUrl
    title: str = Field(min_length=1, max_length=500)
    content: str | None = None
    summary: str | None = None
    language: str | None = None
    original_language: str | None = None
    authors: list[str] | None = None
    published_date: datetime | None = None
    source: str | None = None
    hash: str | None = None


class ArticleCreate(ArticleBase):
    pass


class ArticleResponse(ArticleBase):
    model_config = ConfigDict(from_attributes=True)

    id: int
    created_at: datetime
    updated_at: datetime


class StoryBase(BaseModel):
    title: str
    summary: str | None = None
    topic: str | None = None
    cluster_id: str


class StoryResponse(StoryBase):
    model_config = ConfigDict(from_attributes=True)

    id: int
    created_at: datetime
    updated_at: datetime
    articles: list[ArticleResponse] = Field(default_factory=list)


class TopicCreate(BaseModel):
    query: str = Field(min_length=1, max_length=500)
    label: str | None = None
    language: str | None = None
    is_system: bool = False


class TopicResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    query: str
    label: str | None = None
    language: str | None = None
    is_system: bool
    is_active: bool
    created_at: datetime
    last_run_at: datetime | None = None


class UserResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    email: str
    created_at: datetime
class UserRegister(BaseModel):
    email: str = Field(min_length=3, max_length=255, pattern=r"^[^\s@]+@[^\s@]+\.[^\s@]+$")
    password: str = Field(min_length=8, max_length=256)


class UserLogin(BaseModel):
    email: str = Field(min_length=3, max_length=255)
    password: str = Field(min_length=1, max_length=256)


class TokenResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    expires_in: int