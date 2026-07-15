from app.schemas import SummarizeNewsRequest


def test_normalizes_news_api_payload() -> None:
    request = SummarizeNewsRequest.model_validate(
        {
            "status": "ok",
            "totalResults": 1,
            "articles": [
                {
                    "title": "A release",
                    "url": "https://example.com/release",
                    "source": {"name": "Example"},
                    "publishedAt": "2026-07-15T00:00:00Z",
                    "content": "Details",
                }
            ],
        }
    )

    assert request.articles[0].source == "Example"
    assert request.articles[0].published_at == "2026-07-15T00:00:00Z"
    assert request.articles[0].text == "Details"


def test_drops_external_items_without_required_fields() -> None:
    request = SummarizeNewsRequest.model_validate(
        {"results": [{"title": "Missing URL"}, {"url": "https://example.com"}]}
    )

    assert request.articles == []
