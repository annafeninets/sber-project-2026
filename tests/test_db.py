from app.config.settings import Settings


def test_database_url_escapes_special_characters() -> None:
    settings = Settings(POSTGRES_PASSWORD="p@ss:/word")

    assert "p%40ss%3A%2Fword" in settings.DATABASE_URL
