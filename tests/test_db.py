import pytest
from pydantic import ValidationError

from app.config.settings import Settings


def test_database_url_escapes_special_characters() -> None:
    settings = Settings(POSTGRES_PASSWORD="p@ss:/word")

    assert "p%40ss%3A%2Fword" in settings.DATABASE_URL


def test_production_rejects_placeholder_secrets() -> None:
    with pytest.raises(ValidationError):
        Settings(
            APP_ENV="production",
            API_KEY="replace-with-a-long-random-api-key",
            JWT_SECRET="replace-with-at-least-32-random-bytes",
            COOKIE_SECURE=True,
        )
