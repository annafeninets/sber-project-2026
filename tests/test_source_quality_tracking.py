from contextlib import nullcontext

from app import pipeline
from app.storage.repositories.source_quality_repository import SourceQualityAggregate


def test_extraction_success_rate_is_none_when_nothing_was_fetched() -> None:
    stat = SourceQualityAggregate(
        key="example.com", fetched=0, ok=0, too_short=0, failed=0, language_unknown=0, avg_text_length=0.0
    )
    assert stat.extraction_success_rate is None


def test_extraction_success_rate_is_computed_from_ok_over_fetched() -> None:
    stat = SourceQualityAggregate(
        key="example.com", fetched=20, ok=5, too_short=10, failed=5, language_unknown=0, avg_text_length=300.0
    )
    assert stat.extraction_success_rate == 0.25


class FakeSourceQualityRepository:
    def __init__(self, db):
        pass

    def list_domain_stats(self, days, min_samples):
        return [
            SourceQualityAggregate(
                key="bad.example", fetched=30, ok=6, too_short=20, failed=4, language_unknown=0, avg_text_length=80.0
            ),
            SourceQualityAggregate(
                key="good.example",
                fetched=30,
                ok=27,
                too_short=2,
                failed=1,
                language_unknown=0,
                avg_text_length=4000.0,
            ),
        ]

    def list_source_type_stats(self, days, min_samples):
        return [
            SourceQualityAggregate(
                key="tavily", fetched=25, ok=5, too_short=18, failed=2, language_unknown=0, avg_text_length=100.0
            )
        ]


def _patch_common(monkeypatch, *, lock_acquired: bool = True):
    warnings: list[str] = []
    monkeypatch.setattr(pipeline, "SourceQualityRepository", FakeSourceQualityRepository)
    monkeypatch.setattr(pipeline, "get_db", lambda: nullcontext(object()))
    monkeypatch.setattr(pipeline.redis_client, "try_acquire_quality_check_lock", lambda ttl: lock_acquired)
    monkeypatch.setattr(pipeline.logger, "warning", warnings.append)
    return warnings


def test_check_source_quality_warns_only_for_stats_below_threshold(monkeypatch) -> None:
    warnings = _patch_common(monkeypatch)
    monkeypatch.setattr(pipeline.settings, "SOURCE_QUALITY_CHECK_ENABLED", True)
    monkeypatch.setattr(pipeline.settings, "SOURCE_QUALITY_MIN_SUCCESS_RATE", 0.3)

    pipeline._check_source_quality()

    joined = "\n".join(warnings)
    assert "bad.example" in joined
    assert "SOURCE_DOMAIN_DENYLIST" in joined
    assert "tavily" in joined
    assert "GENERIC_SEARCH_SOURCE_TYPES" in joined
    # good.example has a 90% success rate — must not be flagged
    assert "good.example" not in joined


def test_check_source_quality_does_nothing_when_disabled(monkeypatch) -> None:
    warnings = _patch_common(monkeypatch)
    monkeypatch.setattr(pipeline.settings, "SOURCE_QUALITY_CHECK_ENABLED", False)

    pipeline._check_source_quality()

    assert warnings == []


def test_check_source_quality_is_throttled_by_redis_cooldown(monkeypatch) -> None:
    """
    Второй прогон в течение cooldown-окна не должен даже трогать репозиторий —
    иначе каждый обычный discovery-прогон заново логировал бы то же самое.
    """
    calls: list[str] = []

    class NoisyRepository(FakeSourceQualityRepository):
        def list_domain_stats(self, days, min_samples):
            calls.append("domain")
            return []

        def list_source_type_stats(self, days, min_samples):
            calls.append("source_type")
            return []

    monkeypatch.setattr(pipeline, "SourceQualityRepository", NoisyRepository)
    monkeypatch.setattr(pipeline, "get_db", lambda: nullcontext(object()))
    monkeypatch.setattr(pipeline.redis_client, "try_acquire_quality_check_lock", lambda ttl: False)
    monkeypatch.setattr(pipeline.settings, "SOURCE_QUALITY_CHECK_ENABLED", True)

    pipeline._check_source_quality()

    assert calls == []


def test_check_source_quality_swallows_repository_errors(monkeypatch) -> None:
    """Сбой сбора статистики не должен ронять сам прогон discovery."""

    class BrokenRepository:
        def __init__(self, db):
            raise RuntimeError("db unavailable")

    warnings: list[str] = []
    monkeypatch.setattr(pipeline, "SourceQualityRepository", BrokenRepository)
    monkeypatch.setattr(pipeline, "get_db", lambda: nullcontext(object()))
    monkeypatch.setattr(pipeline.redis_client, "try_acquire_quality_check_lock", lambda ttl: True)
    monkeypatch.setattr(pipeline.settings, "SOURCE_QUALITY_CHECK_ENABLED", True)
    monkeypatch.setattr(pipeline.logger, "warning", warnings.append)

    pipeline._check_source_quality()  # must not raise

    assert any("Could not evaluate source quality stats" in message for message in warnings)


def test_check_source_quality_ignores_stats_with_no_samples(monkeypatch) -> None:
    """extraction_success_rate is None (fetched == 0) must never be treated as a low rate."""

    class EmptyRepository:
        def __init__(self, db):
            pass

        def list_domain_stats(self, days, min_samples):
            return [
                SourceQualityAggregate(
                    key="quiet.example",
                    fetched=0,
                    ok=0,
                    too_short=0,
                    failed=0,
                    language_unknown=0,
                    avg_text_length=0.0,
                )
            ]

        def list_source_type_stats(self, days, min_samples):
            return []

    warnings: list[str] = []
    monkeypatch.setattr(pipeline, "SourceQualityRepository", EmptyRepository)
    monkeypatch.setattr(pipeline, "get_db", lambda: nullcontext(object()))
    monkeypatch.setattr(pipeline.redis_client, "try_acquire_quality_check_lock", lambda ttl: True)
    monkeypatch.setattr(pipeline.settings, "SOURCE_QUALITY_CHECK_ENABLED", True)
    monkeypatch.setattr(pipeline.logger, "warning", warnings.append)

    pipeline._check_source_quality()

    assert warnings == []
def test_check_source_quality_applies_auto_action_when_enabled(monkeypatch) -> None:
    """
    С SOURCE_QUALITY_AUTO_ACTION_ENABLED=True плохие домены/source_type не
    только логируются, но и реально записываются во временный Redis-backed
    auto-denylist/auto-demote (см. app.discovery.clients.service.discover()
    и _update_article_importance, которые их читают).
    """
    warnings = _patch_common(monkeypatch)
    monkeypatch.setattr(pipeline.settings, "SOURCE_QUALITY_CHECK_ENABLED", True)
    monkeypatch.setattr(pipeline.settings, "SOURCE_QUALITY_MIN_SUCCESS_RATE", 0.3)
    monkeypatch.setattr(pipeline.settings, "SOURCE_QUALITY_AUTO_ACTION_ENABLED", True)
    monkeypatch.setattr(pipeline.settings, "SOURCE_QUALITY_AUTO_ACTION_TTL_HOURS", 48)

    recorded_domains = {}
    recorded_source_types = {}
    monkeypatch.setattr(
        pipeline.redis_client,
        "set_auto_denylisted_domains",
        lambda domains, ttl: recorded_domains.update(domains=domains, ttl=ttl),
    )
    monkeypatch.setattr(
        pipeline.redis_client,
        "set_auto_demoted_source_types",
        lambda source_types, ttl: recorded_source_types.update(source_types=source_types, ttl=ttl),
    )

    pipeline._check_source_quality()

    assert recorded_domains == {"domains": {"bad.example"}, "ttl": 48 * 3600}
    assert recorded_source_types == {"source_types": {"tavily"}, "ttl": 48 * 3600}
    assert any("Автоматически применено" in message for message in warnings)


def test_check_source_quality_does_not_touch_redis_when_auto_action_disabled(monkeypatch) -> None:
    _patch_common(monkeypatch)
    monkeypatch.setattr(pipeline.settings, "SOURCE_QUALITY_CHECK_ENABLED", True)
    monkeypatch.setattr(pipeline.settings, "SOURCE_QUALITY_MIN_SUCCESS_RATE", 0.3)
    monkeypatch.setattr(pipeline.settings, "SOURCE_QUALITY_AUTO_ACTION_ENABLED", False)

    def _must_not_be_called(*args, **kwargs):
        raise AssertionError("auto-action must not touch Redis when disabled")

    monkeypatch.setattr(pipeline.redis_client, "set_auto_denylisted_domains", _must_not_be_called)
    monkeypatch.setattr(pipeline.redis_client, "set_auto_demoted_source_types", _must_not_be_called)

    pipeline._check_source_quality()  # must not raise    