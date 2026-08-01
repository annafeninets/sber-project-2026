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


class UserApiResponse(BaseModel):
    id: str
    email: str
    display_name: str = Field(alias="displayName")


class LoginRequest(UserCreate):
    pass


class AccessTokenResponse(BaseModel):
    access_token: str = Field(serialization_alias="accessToken")
    token_type: str = Field(default="bearer", serialization_alias="tokenType")
    expires_in: int = Field(serialization_alias="expiresIn")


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


class UserActionUpdateRequest(BaseModel):
    """
    Частичное обновление — все поля опциональны, присланы будут только
    изменившиеся. read_time_seconds/scroll_depth обычно отправляются вместе,
    на unmount страницы истории.
    """

    opened: bool | None = None
    read_time_seconds: int | None = Field(default=None, ge=0, alias="readTimeSeconds")
    scroll_depth: float | None = Field(default=None, ge=0.0, le=1.0, alias="scrollDepth")
    liked: bool | None = None
    disliked: bool | None = None
    bookmarked: bool | None = None
    shared: bool | None = None
    opened_source: bool | None = Field(default=None, alias="openedSource")

    model_config = ConfigDict(populate_by_name=True)


class UserActionResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True, populate_by_name=True)

    story_id: str = Field(alias="storyId")
    opened: bool
    read_time_seconds: int = Field(alias="readTimeSeconds")
    scroll_depth: float = Field(alias="scrollDepth")
    liked: bool
    disliked: bool
    bookmarked: bool
    shared: bool
    opened_source: bool = Field(alias="openedSource")
    interest_score: float = Field(alias="interestScore")


class CollectionJobResponse(BaseModel):
    topic_id: str = Field(alias="topicId")
    task_id: str = Field(alias="taskId")
    status: str


class UserTriggerCreateRequest(BaseModel):
    """ "Следить за: OpenAI/NVIDIA/Ukraine" — topic_id того топика (свой custom или системный), по которому заводить уведомления."""

    topic_id: int = Field(alias="topicId")

    model_config = ConfigDict(populate_by_name=True)


class UserTriggerResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True, populate_by_name=True)

    id: str
    topic_id: str = Field(alias="topicId")
    topic_label: str = Field(alias="topicLabel")
    created_at: datetime = Field(alias="createdAt")


class NotificationResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True, populate_by_name=True)

    id: str
    story_id: str = Field(alias="storyId")
    message: str
    read: bool
    clicked: bool
    created_at: datetime = Field(alias="createdAt")


class NotificationEngagementStatsResponse(BaseModel):
    model_config = ConfigDict(populate_by_name=True)

    total: int
    clicked: int
    click_rate: float = Field(alias="clickRate")
    clicked_and_opened_story: int = Field(alias="clickedAndOpenedStory")


class DigestResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True, populate_by_name=True)

    id: str
    digest_type: str = Field(alias="digestType")
    title: str
    period_start: datetime = Field(alias="periodStart")
    period_end: datetime = Field(alias="periodEnd")
    created_at: datetime = Field(alias="createdAt")
    stories: list[dict]
