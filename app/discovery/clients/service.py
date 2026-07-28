import asyncio

from app.config.logging import logger
from app.config.settings import settings
from app.core.enums import GENERIC_SEARCH_SOURCE_TYPES
from app.discovery.clickbait import find_templated_domains, group_titles_by_domain, is_clickbait_title
from app.discovery.clients.brave import brave
from app.discovery.clients.currents import currents
from app.discovery.clients.mediacloud_source import mediacloud_service
from app.discovery.clients.miniflux import miniflux_service
from app.discovery.clients.rss_client import RSSClient
from app.discovery.clients.searchapi import searchapi
from app.discovery.clients.serper import serper
from app.discovery.clients.tavily import tavily
from app.discovery.clients.thenewsapi import thenewsapi
from app.discovery.clients.you import you
from app.discovery.domains import domain_of
from app.processing.embeddings import embedding_model
from app.storage.redis import redis_client

SOURCE_TIMEOUT_SECONDS = 30


def _filter_by_relevance(articles: list[dict], query: str) -> list[dict]:
    """
    Отсекает статьи от общих веб-поисковиков (SearchApi/Tavily/Serper/Brave),
    у которых эмбеддинг title+description слабо похож на эмбеддинг query —
    эти источники ищут по ключевым словам без гарантии реальной
    тематической близости и были основным источником "странных" статей в
    выдаче.

    Выполняется на title+description, до скачивания/извлечения полного текста.

    Статьи, отфильтрованные здесь, не попадают в SourceQualitySample: "нерелевантно запросу" и "домен
    плохо извлекается" два независимых сигнала. Домен, с которого Serper
    иногда приносит статьи не по теме, может при этом извлекаться
    (полный, длинный текст) — смешивать эти сигналы занизило бы его
    extraction_success_rate за то, что не имеет отношения к качеству
    извлечения текста.
    """
    candidate_indices = [
        i for i, article in enumerate(articles) if article.get("source_type") in GENERIC_SEARCH_SOURCE_TYPES
    ]
    if not candidate_indices:
        return articles

    texts = [query] + [
        f"{articles[i].get('title', '')}. {articles[i].get('description', '')}".strip() for i in candidate_indices
    ]
    embeddings = embedding_model.get_embeddings(texts)
    query_vector = embeddings[0]

    query_norm = sum(component * component for component in query_vector) ** 0.5
    if query_norm < 1e-6:
        # Запрос короче ~10 символов после strip (например "AI") не получает
        # настоящий эмбеддинг — только нулевой вектор-заглушку. без этой
        # проверки фильтр отбрасывал бы все статьи от generic-поиска для
        # любого короткого запроса — это ложное срабатывание фильтра
        # ("не смогли посчитать похожесть"), а не сигнал о нерелевантности.
        return articles

    dropped = 0
    keep = set(range(len(articles))) - set(candidate_indices)
    for candidate_index, vector in zip(candidate_indices, embeddings[1:], strict=True):
        similarity = sum(a * b for a, b in zip(query_vector, vector, strict=True))
        if similarity >= settings.RELEVANCE_MIN_SIMILARITY:
            keep.add(candidate_index)
        else:
            dropped += 1

    if dropped:
        logger.info(f"Relevance filter dropped {dropped} generic-search article(s) unrelated to query='{query}'")
    return [article for i, article in enumerate(articles) if i in keep]


class DiscoveryService:
    def __init__(self):
        self.sources = [
            RSSClient(
                [
                    "https://lenta.ru/rss",
                    "https://www.rbc.ru/rss/main/",
                    "https://feeds.bbci.co.uk/news/rss.xml",
                    "https://rss.nytimes.com/services/xml/rss/nyt/World.xml",
                ]
            ),
            searchapi,
            tavily,
            serper,
            brave,
            thenewsapi,
            currents,
            mediacloud_service,
            miniflux_service,
            you,
        ]

    async def discover(self, query: str | None = None, limit: int = 200) -> list[dict]:
        """
        Централизованная точка входа в discovery.

        query=None  -> "фоновый" режим: только источники-фиды отдают последние
                        новости, поисковые движки (SearchApi/Tavily/Serper/Brave) себя
                        пропускают, MediaCloud использует wildcard "*".
        query="..." -> целевой поиск по теме/запросу: поисковые движки реально
                        ищут по нему, фиды по-прежнему просто отдают последнее.
        """

        async def fetch_source(source):
            try:
                source_name = getattr(source, "source_type", type(source).__name__)
                async with asyncio.timeout(SOURCE_TIMEOUT_SECONDS):
                    articles = await source.fetch(query=query, limit=35)
                return source_name, articles
            except TimeoutError:
                source_name = getattr(source, "source_type", type(source).__name__)
                logger.warning(f"Source {source_name} timed out after {SOURCE_TIMEOUT_SECONDS} seconds")
                return source_name, []
            except Exception as e:
                source_name = type(source).__name__
                logger.warning(f"Source {source_name} failed: {e}")
                return source_name, []

        fetched = await asyncio.gather(*(fetch_source(source) for source in self.sources))
        denylist = settings.source_domain_denylist_set
        if settings.SOURCE_QUALITY_AUTO_ACTION_ENABLED:
            # Домены, автоматически выявленные _check_source_quality как
            # устойчиво плохо извлекающиеся — временные,
            # с TTL.
            # Без этого объединения авто-denylist только логировался бы и
            # писался в Redis, но статьи с этих доменов продолжали бы
            # доходить до скачивания.
            denylist = denylist | redis_client.get_auto_denylisted_domains()
        all_articles = []
        seen_urls = set()
        for source_name, articles in fetched:
            added = 0
            denied = 0
            for article in articles:
                url = article.get("url")
                if not url or url in seen_urls:
                    continue
                if denylist and domain_of(url) in denylist:
                    denied += 1
                    continue
                seen_urls.add(url)
                all_articles.append(article)
                added += 1
            denied_note = f", skipped {denied} denylisted" if denied else ""
            logger.info(
                f"Source {source_name} contributed {added} unique articles"
                f" (total fetched: {len(articles)}{denied_note})"
            )

        if settings.CLICKBAIT_TITLE_FILTER_ENABLED:
            kept, dropped_count = [], 0
            for article in all_articles:
                if is_clickbait_title(article.get("title")):
                    dropped_count += 1
                else:
                    kept.append(article)
            if dropped_count:
                logger.info(f"Clickbait title filter dropped {dropped_count} article(s)")
            all_articles = kept

        if settings.TEMPLATE_SPAM_FILTER_ENABLED:
            titles_by_domain = group_titles_by_domain(all_articles, domain_of)
            templated_domains = find_templated_domains(
                titles_by_domain,
                min_articles=settings.TEMPLATE_SPAM_MIN_ARTICLES,
                min_similarity=settings.TEMPLATE_SPAM_MIN_SIMILARITY,
            )
            if templated_domains:
                logger.info(f"Template-spam filter dropped domain(s): {', '.join(sorted(templated_domains))}")
                all_articles = [a for a in all_articles if domain_of(a.get("url", "")) not in templated_domains]

        if query and settings.RELEVANCE_FILTER_ENABLED:
            all_articles = await asyncio.to_thread(_filter_by_relevance, all_articles, query)

        logger.info(f"Total unique articles discovered: {len(all_articles)}")
        return all_articles[:limit]
