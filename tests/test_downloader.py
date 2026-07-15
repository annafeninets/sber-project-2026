from unittest.mock import Mock

from app.ingestion.downloader import Downloader


def test_download_returns_html() -> None:
    downloader = Downloader()
    response = Mock()
    response.headers = {"Content-Type": "text/html; charset=utf-8"}
    response.text = "<html><body>ok</body></html>"
    response.raise_for_status.return_value = None
    downloader.session.get = Mock(return_value=response)

    assert downloader.download("https://example.com", max_retries=1) == response.text


def test_download_rejects_non_html() -> None:
    downloader = Downloader()
    response = Mock()
    response.headers = {"Content-Type": "application/pdf"}
    response.raise_for_status.return_value = None
    downloader.session.get = Mock(return_value=response)

    assert downloader.download("https://example.com/file.pdf", max_retries=1) is None
