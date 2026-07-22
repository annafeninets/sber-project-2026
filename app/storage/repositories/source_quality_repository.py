from collections.abc import Sequence
from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import Any

from sqlalchemy import case, func, select

from app.core.models import SourceQualitySample

from .base import BaseRepository


@dataclass
class SourceQualityAggregate:
    """
    Агрегат за rolling-окно — либо
    по domain, либо по source_type
    (кандидаты на понижение веса в GENERIC_SEARCH_SOURCE_TYPES).
    """

    key: str
    fetched: int
    ok: int
    too_short: int
    failed: int
    language_unknown: int
    avg_text_length: float

    @property
    def extraction_success_rate(self) -> float | None:
        return round(self.ok / self.fetched, 2) if self.fetched else None


class SourceQualityRepository(BaseRepository):
    def bulk_record(self, samples: list[dict]) -> None:
        """
        Один bulk-insert на ingestion-прогон (а не по строке за раз) — дешёвая
        операция независимо от того, сколько статей было в прогоне.
        samples: [{"source_type": str|None, "domain": str, "outcome": "ok"|"too_short"|"failed",
                    "text_length": int, "language_unknown": bool}, ...]
        """
        if not samples:
            return
        self.db.add_all(SourceQualitySample(**sample) for sample in samples)
        self.commit()

    def list_domain_stats(self, days: int = 14, min_samples: int = 5) -> Sequence[SourceQualityAggregate]:
        """Агрегат по домену за последние ``days`` дней — сигнал для SOURCE_DOMAIN_DENYLIST."""
        return self._aggregate(SourceQualitySample.domain, days, min_samples)

    def list_source_type_stats(self, days: int = 14, min_samples: int = 5) -> Sequence[SourceQualityAggregate]:
        """Агрегат по source_type за последние ``days`` дней — сигнал для GENERIC_SEARCH_SOURCE_TYPES."""
        return self._aggregate(SourceQualitySample.source_type, days, min_samples)

    def _aggregate(
        self, group_column: Any, days: int, min_samples: int
    ) -> Sequence[SourceQualityAggregate]:
        since = datetime.utcnow() - timedelta(days=days)
        stmt = (
            select(
                group_column.label("key"),
                func.count().label("fetched"),
                func.sum(case((SourceQualitySample.outcome == "ok", 1), else_=0)).label("ok"),
                func.sum(case((SourceQualitySample.outcome == "too_short", 1), else_=0)).label("too_short"),
                func.sum(case((SourceQualitySample.outcome == "failed", 1), else_=0)).label("failed"),
                func.sum(case((SourceQualitySample.language_unknown.is_(True), 1), else_=0)).label(
                    "language_unknown"
                ),
                func.avg(SourceQualitySample.text_length).label("avg_text_length"),
            )
            .where(SourceQualitySample.created_at >= since, group_column.is_not(None))
            .group_by(group_column)
            .having(func.count() >= min_samples)
        )
        rows = self.db.execute(stmt).all()
        return [
            SourceQualityAggregate(
                key=row.key,
                fetched=row.fetched,
                ok=row.ok or 0,
                too_short=row.too_short or 0,
                failed=row.failed or 0,
                language_unknown=row.language_unknown or 0,
                avg_text_length=float(row.avg_text_length or 0.0),
            )
            for row in rows
        ]