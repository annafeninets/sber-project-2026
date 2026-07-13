from app.ingestion.downloader import ArticleDownloader


def test_download():

    downloader = ArticleDownloader()

    result = downloader.download("https://example.com")

    assert result.success is True
    assert result.status_code == 200
    assert result.html is not None
    assert len(result.html) > 100
    assert "<html" in result.html.lower()