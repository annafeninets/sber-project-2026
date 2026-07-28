from enum import StrEnum


class Language(StrEnum):
    EN = "en"
    RU = "ru"
    DE = "de"
    FR = "fr"
    # Add more as needed


class SourceType(StrEnum):
    RSS = "rss"
    GOOGLE_NEWS = "google_news"
    SERPER = "serper"
    SEARCHAPI = "searchapi"
    TAVILY = "tavily"
    BRAVE = "brave"
    YOU = "you"
    THNEWSAPI = "thenewsapi"
    MINIFLUX = "miniflux"
    CURRENTS = "currents"
    MEDIACLOUD = "mediacloud"


# Делаем так, чтобы история, подтверждённая только общим веб-поиском, не получала такой же вес,
# как история, подтверждённая хотя бы одним настоящим новостным источником.
GENERIC_SEARCH_SOURCE_TYPES: frozenset[SourceType] = frozenset(
    {SourceType.SERPER, SourceType.SEARCHAPI, SourceType.TAVILY, SourceType.BRAVE, SourceType.YOU}
)
