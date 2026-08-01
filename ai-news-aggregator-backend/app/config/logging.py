import logging
import os
import sys

from loguru import logger as loguru_logger


def setup_logging(debug: bool | None = None):
    """Configure process logging without requiring a writable local filesystem."""
    loguru_logger.remove()

    if debug is None:
        debug = os.getenv("DEBUG", "false").lower() in {"1", "true", "yes", "on"}
    log_level = "DEBUG" if debug else "INFO"

    loguru_logger.add(
        sys.stdout,
        level=log_level,
        format="<green>{time:YYYY-MM-DD HH:mm:ss}</green> | <level>{level: <8}</level> | <cyan>{name}</cyan>:<cyan>{function}</cyan>:<cyan>{line}</cyan> - <level>{message}</level>",
        colorize=sys.stdout.isatty(),
        enqueue=True,
    )

    log_file = os.getenv("LOG_FILE")
    if log_file:
        loguru_logger.add(
            log_file,
            rotation="10 MB",
            retention="1 week",
            level=log_level,
            enqueue=True,
        )

    logging.basicConfig(level=log_level)

    return loguru_logger


logger = setup_logging()
