"""Simple logging configuration for the application."""

from __future__ import annotations

import logging
import sys


def get_logger(name: str = "meeting_ai", level: int = logging.INFO) -> logging.Logger:
    """Return a configured logger without duplicating stream handlers.

    Args:
        name: Logger name (typically `__name__`).
        level: Logging threshold (default: `logging.INFO`).
    """
    logger = logging.getLogger(name)
    logger.setLevel(level)

    # Avoid adding duplicate handlers across Streamlit script reruns.
    if not logger.handlers:
        handler = logging.StreamHandler(sys.stdout)
        handler.setLevel(level)
        formatter = logging.Formatter(
            fmt="%(asctime)s | %(levelname)s | %(name)s | %(message)s",
            datefmt="%Y-%m-%d %H:%M:%S",
        )
        handler.setFormatter(formatter)
        logger.addHandler(handler)
        logger.propagate = False

    return logger
