import hashlib


def generate_content_hash(text: str) -> str:
    """Generate SHA256 hash from article text for deduplication"""
    if not text:
        return ""
    content = text[:5000].strip()
    return hashlib.sha256(content.encode("utf-8")).hexdigest()
