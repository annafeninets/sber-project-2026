from typing import Dict, Optional
import trafilatura
from app.config.logging import logger

def extract_content(html: str, url: str) -> Optional[Dict]:
    """Extract clean content using Trafilatura"""
    try:
        # Основное извлечение текста
        text = trafilatura.extract(
            html,
            include_comments=False,
            include_formatting=False,
            include_images=False,
            include_links=False,
            no_fallback=False
        )
        
        if not text or len(text.strip()) < 100:
            logger.warning(f"Trafilatura returned too little content for {url}")
            return None

        metadata = trafilatura.extract_metadata(html)
        
        return {
            "url": url,
            "title": metadata.title if metadata and metadata.title else "No Title",
            "text": text,
            "authors": [metadata.author] if metadata and metadata.author else [],
            "language": metadata.language if metadata and metadata.language else "unknown",
            "published_date": metadata.date if metadata else None,
            "source": metadata.sitename if metadata and metadata.sitename else url.split("/")[2].replace("www.", "")
        }
    except Exception as e:
        logger.error(f"Extraction error for {url}: {e}")
        return None