"""
Отчёт о качестве discovery-источников — не про факты (для этого нужен
golden-set с вручную проверенными событиями), а про объективные,
автоматизируемые прокси-метрики: сколько статей от источника реально
извлекается с содержательным текстом, распознаётся язык, дата свежая.

Источник, который стабильно даёт много коротких/пустых/нераспознанных
статей — кандидат на понижение в весе (см. GENERIC_SEARCH_SOURCE_TYPES в
app/pipeline.py._update_article_importance) или добавление в
SOURCE_DOMAIN_DENYLIST, а не обязательно баг в коде.

Помечено @pytest.mark.integration — реально бьёт в API источников и требует
настоящих ключей в .env. Не входит в обычный `pytest -q` прогон:
    poetry run pytest -m integration tests/test_source_quality.py -s
"""

from __future__ import annotations

import asyncio
from dataclasses import dataclass, field
from datetime import datetime, timedelta

import pytest

from app.discovery.clients.currents import currents
from app.discovery.clients.mediacloud_source import mediacloud_service
from app.discovery.clients.miniflux import miniflux_service
from app.discovery.clients.rss_client import RSSClient
from app.discovery.clients.searchapi import searchapi
from app.discovery.clients.serper import serper
from app.discovery.clients.tavily import tavily
from app.discovery.clients.thenewsapi import thenewsapi
from app.ingestion.downloader import downloader
from app.ingestion.extractor import extract_content
from app.ingestion.language import detect_language

QUERY = "artificial intellegent"
SAMPLE_SIZE = 12
FRESHNESS_WINDOW = timedelta(days=365)

FIXED_RSS_FEEDS = [
    "https://lenta.ru/rss",
    "https://www.rbc.ru/rss/main/",
    "https://feeds.bbci.co.uk/news/rss.xml",
    "https://rss.nytimes.com/services/xml/rss/nyt/World.xml",
]

SOURCES = [
    ("rss", RSSClient(FIXED_RSS_FEEDS)),
    ("searchapi", searchapi),
    ("tavily", tavily),
    ("serper", serper),
    ("thenewsapi", thenewsapi),
    ("currents", currents),
    ("mediacloud", mediacloud_service),
    ("miniflux", miniflux_service),
]


@dataclass
class SourceReport:
    name: str
    fetched: int = 0
    extracted_ok: int = 0
    too_short: int = 0
    extraction_failed: int = 0
    language_unknown: int = 0
    stale: int = 0
    no_published_date: int = 0
    text_lengths: list[int] = field(default_factory=list)
    error: str | None = None

    @property
    def extraction_success_rate(self) -> float | None:
        if self.fetched == 0:
            return None
        return round(self.extracted_ok / self.fetched, 2)

    @property
    def avg_text_length(self) -> int:
        return round(sum(self.text_lengths) / len(self.text_lengths)) if self.text_lengths else 0


async def _measure_source(name: str, source, query: str) -> SourceReport:
    report = SourceReport(name=name)
    try:
        articles = await source.fetch(query=query, limit=SAMPLE_SIZE)
    except Exception as exc:
        report.error = f"{type(exc).__name__}: {exc}"
        return report

    report.fetched = len(articles)
    now = datetime.utcnow()

    for raw in articles[:SAMPLE_SIZE]:
        url = raw.get("url")
        published_at = raw.get("published_date") or raw.get("publishedAt")
        if not published_at:
            report.no_published_date += 1
        else:
            try:
                published_dt = datetime.fromisoformat(str(published_at).replace("Z", "+00:00")).replace(tzinfo=None)
                if now - published_dt > FRESHNESS_WINDOW:
                    report.stale += 1
            except ValueError:
                report.no_published_date += 1

        if not url:
            report.extraction_failed += 1
            continue

        try:
            html = await asyncio.to_thread(downloader.download, url, 15, 2)
        except Exception:
            html = None
        extracted = extract_content(html, url) if html else None

        text = (extracted or {}).get("text") or raw.get("description") or raw.get("summary") or ""
        if not text:
            report.extraction_failed += 1
            continue

        report.text_lengths.append(len(text))
        if len(text) < 150:
            report.too_short += 1
            continue

        report.extracted_ok += 1
        lang = detect_language(f"{raw.get('title', '')}. {text}")
        if not lang or lang == "unknown":
            report.language_unknown += 1

    return report


def _print_report(reports: list[SourceReport]) -> None:
    print(
        f"\n{'source':<12} {'fetched':>8} {'extract_ok%':>12} {'too_short':>10} {'no_lang':>8} {'stale':>6} {'avg_len':>8}"
    )
    for r in reports:
        if r.error:
            print(f"{r.name:<12} ERROR: {r.error}")
            continue
        rate = f"{r.extraction_success_rate * 100:.0f}%" if r.extraction_success_rate is not None else "n/a"
        print(
            f"{r.name:<12} {r.fetched:>8} {rate:>12} {r.too_short:>10} "
            f"{r.language_unknown:>8} {r.stale:>6} {r.avg_text_length:>8}"
        )


@pytest.mark.integration
@pytest.mark.asyncio
async def test_source_quality_report() -> None:
    reports = [await _measure_source(name, source, QUERY) for name, source in SOURCES]
    _print_report(reports)

    working_sources = [r for r in reports if r.error is None]
    assert working_sources, (
        "Ни один источник не ответил без ошибки — похоже, сломано что-то общее (сеть/.env), а не конкретный источник."
    )

    fetched_something = [r for r in working_sources if r.fetched > 0]
    assert fetched_something, (
        f"Все {len(working_sources)} источник(ов) без ошибок вернули 0 статей по запросу '{QUERY}' — "
        "проверь query/ключи, это не похоже на нормальную выдачу."
    )

    for r in working_sources:
        if r.fetched == 0:
            continue
        if r.extraction_success_rate is not None and r.extraction_success_rate < 0.3:
            print(
                f"ВНИМАНИЕ: {r.name} — только {r.extraction_success_rate * 100:.0f}% статей дали "
                "содержательный текст. Кандидат на SOURCE_DOMAIN_DENYLIST/понижение веса."
            )
