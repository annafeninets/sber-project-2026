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
    THNEWSAPI = "thenewsapi"
    MINIFLUX = "miniflux"
    CURRENTS = "currents"
    MEDIACLOUD = "mediacloud"
