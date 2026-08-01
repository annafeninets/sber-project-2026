import asyncio

import pytest

from app.discovery.clients import rss_client, service
from app.discovery.clients.rss_client import RSSClient, _unwrap_bing_news_url
from app.discovery.clients.service import DiscoveryService, _filter_by_relevance


@pytest.mark.asyncio
async def test_rss_client_downloads_feed_with_http_timeout(monkeypatch) -> None:
    feed_xml = b"""<?xml version="1.0" encoding="UTF-8"?>
    <rss version="2.0"><channel><title>Example feed</title><item>
    <title>Example news</title><link>https://example.com/news</link>
    <pubDate>Wed, 15 Jul 2026 03:00:00 GMT</pubDate><description>Summary</description>
    </item></channel></rss>"""

    class FakeResponse:
        content = feed_xml

        def raise_for_status(self) -> None:
            return None

    class FakeClient:
        async def __aenter__(self):
            return self

        async def __aexit__(self, *args):
            return None

        async def get(self, url):
            assert url == "https://example.com/feed.xml"
            return FakeResponse()

    monkeypatch.setattr(rss_client.httpx, "AsyncClient", lambda **kwargs: FakeClient())
    monkeypatch.setattr(rss_client.redis_client, "get_feed_items", lambda key: None)
    monkeypatch.setattr(rss_client.redis_client, "cache_feed_items", lambda key, entries: None)

    articles = await RSSClient(["https://example.com/feed.xml"]).fetch(limit=5)

    assert len(articles) == 1
    assert articles[0]["title"] == "Example news"
    assert articles[0]["url"] == "https://example.com/news"
    assert articles[0]["published_date"].year == 2026


@pytest.mark.asyncio
async def test_discovery_source_timeout_does_not_block_other_sources(monkeypatch) -> None:
    class SlowSource:
        async def fetch(self, query=None, limit=35):
            await asyncio.sleep(1)
            return [{"url": "https://example.com/late"}]

    discovery = DiscoveryService.__new__(DiscoveryService)
    discovery.sources = [SlowSource()]
    monkeypatch.setattr(service, "SOURCE_TIMEOUT_SECONDS", 0.01)
    assert await discovery.discover(limit=5) == []


def test_bing_news_redirect_is_unwrapped() -> None:
    redirect = "https://www.bing.com/news/apiclick.aspx?ref=FexRss&url=https%3A%2F%2Fexample.com%2Fnews%3Fa%3D1&c=123"

    assert _unwrap_bing_news_url(redirect) == "https://example.com/news?a=1"


@pytest.mark.asyncio
async def test_discover_merges_static_and_auto_denylist_when_auto_action_enabled(monkeypatch) -> None:
    class FakeSource:
        source_type = "tavily"

        async def fetch(self, query=None, limit=35):
            return [
                {"url": "https://static-bad.example/a", "title": "A"},
                {"url": "https://auto-bad.example/b", "title": "B"},
                {"url": "https://good.example/c", "title": "C"},
            ]

    discovery = DiscoveryService.__new__(DiscoveryService)
    discovery.sources = [FakeSource()]
    monkeypatch.setattr(service.settings, "SOURCE_DOMAIN_DENYLIST", "static-bad.example")
    monkeypatch.setattr(service.settings, "CLICKBAIT_TITLE_FILTER_ENABLED", False)
    monkeypatch.setattr(service.settings, "TEMPLATE_SPAM_FILTER_ENABLED", False)

    monkeypatch.setattr(service.settings, "SOURCE_QUALITY_AUTO_ACTION_ENABLED", False)
    monkeypatch.setattr(service.redis_client, "get_auto_denylisted_domains", lambda: {"auto-bad.example"})
    without_auto_action = await discovery.discover(limit=5)
    assert {a["url"] for a in without_auto_action} == {"https://auto-bad.example/b", "https://good.example/c"}

    monkeypatch.setattr(service.settings, "SOURCE_QUALITY_AUTO_ACTION_ENABLED", True)
    with_auto_action = await discovery.discover(limit=5)
    assert {a["url"] for a in with_auto_action} == {"https://good.example/c"}


@pytest.mark.asyncio
async def test_rss_client_uses_multilingual_query_specific_news_feeds(monkeypatch) -> None:
    requested_urls = []

    class FakeResponse:
        content = b'<rss version="2.0"><channel></channel></rss>'

        def raise_for_status(self) -> None:
            return None

    class FakeClient:
        async def __aenter__(self):
            return self

        async def __aexit__(self, *args):
            return None

        async def get(self, url):
            requested_urls.append(url)
            return FakeResponse()

    monkeypatch.setattr(rss_client.httpx, "AsyncClient", lambda **kwargs: FakeClient())
    monkeypatch.setattr(rss_client.redis_client, "get_feed_items", lambda key: None)
    monkeypatch.setattr(rss_client.redis_client, "cache_feed_items", lambda key, entries: None)

    await RSSClient(["https://example.com/general.xml"]).fetch(query="machine learning", limit=5)

    assert requested_urls == [
        "https://www.bing.com/news/search?q=machine+learning&format=rss&mkt=ru-RU&setlang=ru",
        "https://www.bing.com/news/search?q=machine+learning&format=rss&mkt=en-US&setlang=en",
        "https://www.bing.com/news/search?q=machine+learning&format=rss&mkt=fr-FR&setlang=fr",
        "https://www.bing.com/news/search?q=machine+learning&format=rss&mkt=de-DE&setlang=de",
    ]


def test_relevance_filter_drops_low_similarity_generic_search_articles(monkeypatch) -> None:
    articles = [
        {"title": "GPT-6 released", "description": "OpenAI ships new model", "source_type": "tavily", "url": "a"},
        {"title": "Local bakery news", "description": "Bread prices rise", "source_type": "serper", "url": "b"},
        {"title": "Feed item, kept regardless", "description": "", "source_type": "rss", "url": "c"},
    ]

    def fake_get_embeddings(texts):
        # texts[0] — сам query; дальше по одному на каждую generic-search статью
        # (в порядке their appearance среди articles, т.е. индексы 0 и 1 выше).
        assert texts[0] == "искусственный интеллект"
        return [[1.0, 0.0], [0.9, 0.1], [0.0, 1.0]]

    monkeypatch.setattr(service.embedding_model, "get_embeddings", fake_get_embeddings)
    monkeypatch.setattr(service.settings, "RELEVANCE_MIN_SIMILARITY", 0.5)

    result = _filter_by_relevance(articles, "искусственный интеллект")

    urls = {article["url"] for article in result}
    assert urls == {"a", "c"}  # "b" (не по теме, generic search) отфильтрована; "c" (RSS) не трогаем вообще


def test_relevance_filter_does_not_drop_everything_for_a_short_query(monkeypatch) -> None:
    """
    Короткий запрос вроде "AI" (< 10 символов) не получает настоящий
    эмбеддинг в EmbeddingModel.get_embeddings — только нулевой вектор-заглушку.
    Без явной защиты это привело бы к тому, что косинусная близость с любой
    статьёй равна 0, и фильтр отбросил бы вообще все статьи от generic-поиска
    для любого короткого запроса.
    """
    articles = [
        {"title": "GPT-6 released", "description": "OpenAI ships new model", "source_type": "tavily", "url": "a"},
        {"title": "Local bakery news", "description": "Bread prices rise", "source_type": "serper", "url": "b"},
    ]

    def fake_get_embeddings(texts):
        zero = [0.0, 0.0]
        # Имитирует реальное поведение EmbeddingModel.get_embeddings для
        # текста короче ~10 символов: нулевой вектор вместо настоящего эмбеддинга.
        return [zero] + [[1.0, 0.0], [0.0, 1.0]]

    monkeypatch.setattr(service.embedding_model, "get_embeddings", fake_get_embeddings)
    monkeypatch.setattr(service.settings, "RELEVANCE_MIN_SIMILARITY", 0.5)

    result = _filter_by_relevance(articles, "AI")

    assert {article["url"] for article in result} == {"a", "b"}


class _FakeHttpResponse:
    def __init__(self, status_code: int, payload: dict):
        self.status_code = status_code
        self._payload = payload
        self.text = str(payload)

    def json(self):
        return self._payload


class _FakeHttpClient:
    def __init__(self, response: _FakeHttpResponse):
        self._response = response
        self.last_call: dict | None = None

    async def __aenter__(self):
        return self

    async def __aexit__(self, *args):
        return None

    async def get(self, url, **kwargs):
        self.last_call = {"url": url, **kwargs}
        return self._response

    async def post(self, url, **kwargs):
        self.last_call = {"url": url, **kwargs}
        return self._response


@pytest.mark.asyncio
async def test_brave_client_fetches_and_tags_source_type(monkeypatch) -> None:
    from app.discovery.clients import brave as brave_module

    fake_response = _FakeHttpResponse(
        200,
        {"web": {"results": [{"title": "Заголовок", "url": "https://example.com/a", "description": "Описание"}]}},
    )
    fake_client = _FakeHttpClient(fake_response)
    monkeypatch.setattr(brave_module.httpx, "AsyncClient", lambda **kwargs: fake_client)
    monkeypatch.setattr(brave_module.brave, "api_key", "test-key")

    articles = await brave_module.brave.fetch(query="искусственный интеллект", limit=10)

    assert articles == [
        {
            "title": "Заголовок",
            "url": "https://example.com/a",
            "text": "Описание",
            "source": "Brave Search",
            "published_date": None,
            "source_type": "brave",
        }
    ]
    assert fake_client.last_call["headers"]["X-Subscription-Token"] == "test-key"


@pytest.mark.asyncio
async def test_brave_client_returns_empty_without_query(monkeypatch) -> None:
    from app.discovery.clients import brave as brave_module

    monkeypatch.setattr(brave_module.brave, "api_key", "test-key")

    assert await brave_module.brave.fetch(query=None) == []


@pytest.mark.asyncio
async def test_brave_client_returns_empty_without_api_key(monkeypatch) -> None:
    from app.discovery.clients import brave as brave_module

    monkeypatch.setattr(brave_module.brave, "api_key", None)

    assert await brave_module.brave.fetch(query="test") == []


@pytest.mark.asyncio
async def test_tavily_and_serper_tag_source_type(monkeypatch) -> None:
    """
    Регрессионный тест: раньше ни tavily.py, ни serper.py не проставляли
    source_type в возвращаемых статьях вообще - из-за этого
    GENERIC_SEARCH_SOURCE_TYPES-фильтрация (relevance-фильтр, понижение веса
    в _update_article_importance) молча не применялась к этим двум
    источникам - именно для них и строился relevance-фильтр.
    """
    from app.discovery.clients import serper as serper_module
    from app.discovery.clients import tavily as tavily_module

    tavily_response = _FakeHttpResponse(
        200, {"results": [{"title": "Заголовок", "url": "https://example.com/t", "content": "Текст"}]}
    )
    monkeypatch.setattr(tavily_module.httpx, "AsyncClient", lambda **kwargs: _FakeHttpClient(tavily_response))
    monkeypatch.setattr(tavily_module.tavily, "api_key", "test-key")
    tavily_articles = await tavily_module.tavily.fetch(query="ии", limit=5)
    assert tavily_articles[0]["source_type"] == "tavily"

    serper_response = _FakeHttpResponse(
        200, {"organic": [{"title": "Заголовок", "link": "https://example.com/s", "snippet": "Текст"}]}
    )
    monkeypatch.setattr(serper_module.httpx, "AsyncClient", lambda **kwargs: _FakeHttpClient(serper_response))
    monkeypatch.setattr(serper_module.serper, "api_key", "test-key")
    serper_articles = await serper_module.serper.fetch(query="ии", limit=5)
    assert serper_articles[0]["source_type"] == "serper"


def test_is_clickbait_title_flags_known_patterns() -> None:
    from app.discovery.clickbait import is_clickbait_title

    assert is_clickbait_title("ШОК: вы не поверите, что произошло дальше!!!")
    assert is_clickbait_title("You won't believe what happened next")
    assert is_clickbait_title("ЭТО ЗАГОЛОВОК ПОЛНОСТЬЮ КАПСЛОКОМ И БЕЗ СМЫСЛА")
    assert is_clickbait_title("Что???")
    assert not is_clickbait_title("OpenAI выпустила новую модель GPT-6")
    assert not is_clickbait_title(None)
    assert not is_clickbait_title("")


def test_find_templated_domains_flags_repeated_title_structure() -> None:
    from app.discovery.clickbait import find_templated_domains

    titles_by_domain = {
        "marketbeat.example": [
            "Acme Corporation Inc to Release Quarterly Earnings Results on Tuesday Morning",
            "Globex Corporation Inc to Release Quarterly Earnings Results on Tuesday Morning",
            "Initech Corporation Inc to Release Quarterly Earnings Results on Tuesday Morning",
            "Umbrella Corporation Inc to Release Quarterly Earnings Results on Wednesday Morning",
        ],
        "real-news.example": [
            "OpenAI выпустила новую модель GPT-6",
            "Центробанк повысил ключевую ставку",
            "В Москве прошёл митинг за экологию",
            "Учёные нашли новый вид бабочек в Амазонии",
        ],
    }

    result = find_templated_domains(titles_by_domain, min_articles=4, min_similarity=0.55)

    assert result == {"marketbeat.example"}


def test_find_templated_domains_ignores_domains_below_min_articles() -> None:
    from app.discovery.clickbait import find_templated_domains

    titles_by_domain = {
        "marketbeat.example": [
            "Acme Corp to release earnings on Tuesday",
            "Globex Inc to release earnings on Tuesday",
        ],
    }

    result = find_templated_domains(titles_by_domain, min_articles=4, min_similarity=0.55)

    assert result == set()
