"""Structured stdlib logging configuration for BRIDGE."""

from __future__ import annotations

import logging
import sys

from .config import Settings


def configure_logging(settings: Settings) -> logging.Logger:
    """Configure root application logging without exposing secrets."""
    level = getattr(logging, settings.log_level, logging.INFO)
    formatter = logging.Formatter(
        fmt="%(asctime)s | %(levelname)-8s | %(name)s | %(message)s",
        datefmt="%Y-%m-%dT%H:%M:%SZ",
    )

    root_logger = logging.getLogger("bridge")
    root_logger.setLevel(level)
    root_logger.handlers.clear()

    handler = logging.StreamHandler(sys.stdout)
    handler.setLevel(level)
    handler.setFormatter(formatter)
    root_logger.addHandler(handler)
    root_logger.propagate = False
    return root_logger
