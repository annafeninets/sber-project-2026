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
    topic_id: int | None = None
    centroid: list[float] | None = None
    cluster_id: str


class StoryResponse(StoryBase):
    model_config = ConfigDict(from_attributes=True)

    id: int
    created_at: datetime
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


class UserCreate(BaseModel):
    email: str = Field(min_length=3, max_length=255, pattern=r"^[^\s@]+@[^\s@]+\.[^\s@]+$")
    password: str = Field(min_length=8, max_length=128)


class UserResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    email: str
    created_at: datetime


class UserApiResponse(BaseModel):
    id: str
    email: str
    display_name: str = Field(alias="displayName")


class LoginRequest(UserCreate):
    pass


# Names used by the AI-5 auth router. They intentionally share the validated
# contract of the established API instead of maintaining two divergent schemas.
class UserRegister(UserCreate):
    pass


class UserLogin(BaseModel):
    email: str = Field(min_length=3, max_length=255)
    password: str = Field(min_length=1, max_length=256)


class AccessTokenResponse(BaseModel):
    access_token: str = Field(serialization_alias="accessToken")
    token_type: str = Field(default="bearer", serialization_alias="tokenType")
    expires_in: int = Field(serialization_alias="expiresIn")


class TokenResponse(AccessTokenResponse):
    pass


class RegistrationResponse(AccessTokenResponse):
    user: UserApiResponse


class PasswordChangeRequest(BaseModel):
    new_password: str = Field(alias="newPassword", min_length=8, max_length=128)


class TopicApiResponse(BaseModel):
    id: str
    name: str
    slug: str
    kind: str
    subscribed: bool
    owner_id: str | None = Field(default=None, alias="ownerId")
    last_run_at: datetime | None = Field(default=None, alias="lastRunAt")


class NewsTopicResponse(BaseModel):
    id: str
    name: str
    slug: str


class NewsItemResponse(BaseModel):
    id: str
    topic_id: str = Field(alias="topicId")
    topic: NewsTopicResponse
    title: str
    summary: str
    body: list[str] | None = None
    cover_url: str | None = Field(default=None, alias="coverUrl")
    source_url: str | None = Field(default=None, alias="sourceUrl")
    published_at: datetime = Field(alias="publishedAt")
    source: str | None = None
    read: bool
    importance_score: float = Field(default=0.0, alias="importanceScore")
    summary_generated_by: str = Field(default="extractive", alias="summaryGeneratedBy")
    original_language: str | None = Field(default=None, alias="originalLanguage")
    translated: bool = False


class PaginatedNewsResponse(BaseModel):
    items: list[NewsItemResponse]
    page: int
    page_size: int = Field(alias="pageSize")
    total: int
    has_more: bool = Field(alias="hasMore")


class ReadStateResponse(BaseModel):
    read: bool


class CollectionJobResponse(BaseModel):
    topic_id: str = Field(alias="topicId")
    task_id: str = Field(alias="taskId")
    status: str
