"""Structured logging configuration for CertifyPro."""

import logging
import sys


def setup_logging(log_level: str = "INFO") -> None:
    """Configures application-wide structured logging.

    Args:
        log_level: Desired log level string (e.g. 'DEBUG', 'INFO', 'WARNING', 'ERROR').
    """
    numeric_level = getattr(logging, log_level.upper(), logging.INFO)

    log_format = (
        "%(asctime)s | %(levelname)-8s | %(name)s:%(funcName)s:%(lineno)d - %(message)s"
    )

    logging.basicConfig(
        level=numeric_level,
        format=log_format,
        handlers=[
            logging.StreamHandler(sys.stdout)
        ],
        force=True
    )

    logger = logging.getLogger("certifypro")
    logger.setLevel(numeric_level)
    logger.info("Structured logging initialized at level: %s", log_level)
