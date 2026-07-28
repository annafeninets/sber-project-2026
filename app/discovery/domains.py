from urllib.parse import urlparse


def domain_of(url: str) -> str:
    """example.com из любого варианта URL (с/без www., схемы, пути)."""
    try:
        return urlparse(url).netloc.lower().removeprefix("www.")
    except ValueError:
        return ""
