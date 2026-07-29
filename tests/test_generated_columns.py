from sqlalchemy.schema import FetchedValue

from app.core.models import Article


def test_search_vector_is_declared_as_server_generated() -> None:
    """ORM must never send an explicit value for PostgreSQL's generated column."""
    column = Article.__table__.c.search_vector

    assert isinstance(column.server_default, FetchedValue)
    assert isinstance(column.server_onupdate, FetchedValue)
