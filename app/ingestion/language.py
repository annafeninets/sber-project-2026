from langdetect import detect, DetectorFactory
from app.config.logging import logger

# Make language detection deterministic
DetectorFactory.seed = 0

def detect_language(text: str) -> str:
    """Detect language using langdetect"""
    if not text or len(text.strip()) < 30:
        return "unknown"
    
    try:
        lang = detect(text[:1000]) 
        return lang
    except Exception as e:
        logger.debug(f"Language detection failed: {e}")
        return "unknown"