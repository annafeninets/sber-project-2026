import requests
from typing import Optional
from app.config.logging import logger
import time

class Downloader:
    def __init__(self):
        self.session = requests.Session()
        self.session.headers.update({
            "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
                          "(KHTML, like Gecko) Chrome/127.0.0.0 Safari/537.36"
        })

    def download(self, url: str, timeout: int = 15, max_retries: int = 3) -> Optional[str]:
        """Download HTML with retries. Пропускает не-HTML ответы (PDF, изображения и т.п.)"""
        for attempt in range(max_retries):
            try:
                response = self.session.get(url, timeout=timeout, allow_redirects=True)
                response.raise_for_status()

                content_type = response.headers.get("Content-Type", "").split(";")[0].strip().lower()
                if content_type and not any(
                    content_type.startswith(t) for t in ("text/html", "application/xhtml+xml")
                ):
                    logger.info(f"Skipping non-HTML content ({content_type}) for {url}")
                    return None

                logger.debug(f"Downloaded {url} ({len(response.text)} chars)")
                return response.text
            except Exception as e:
                logger.warning(f"Attempt {attempt+1}/{max_retries} failed for {url}: {e}")
                if attempt < max_retries - 1:
                    time.sleep(1 * (attempt + 1))  
                continue
        logger.error(f"Failed to download {url} after {max_retries} attempts")
        return None

downloader = Downloader()