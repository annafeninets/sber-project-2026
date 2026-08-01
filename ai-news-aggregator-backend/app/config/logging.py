import logging
import sys
from loguru import logger as loguru_logger

def setup_logging(debug: bool = True):
    """Настраивает loguru и возвращает logger"""
    loguru_logger.remove()  
    
    log_level = "DEBUG" if debug else "INFO"
    
    loguru_logger.add(
        sys.stdout,
        level=log_level,
        format="<green>{time:YYYY-MM-DD HH:mm:ss}</green> | <level>{level: <8}</level> | <cyan>{name}</cyan>:<cyan>{function}</cyan>:<cyan>{line}</cyan> - <level>{message}</level>",
        colorize=True,
        enqueue=True,
    )
    
    loguru_logger.add(
        "logs/app.log",
        rotation="10 MB",
        retention="1 week",
        level=log_level,
        enqueue=True,
    )
    
    
    logging.basicConfig(level=log_level)
    
    return loguru_logger

logger = setup_logging()