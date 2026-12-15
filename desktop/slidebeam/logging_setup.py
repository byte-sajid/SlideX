"""Logging configuration: rotating file log plus concise console output."""

from __future__ import annotations

import logging
import os
from logging.handlers import RotatingFileHandler
from pathlib import Path

from .config import log_path

_FORMAT = "%(asctime)s %(levelname)-7s [%(threadName)s] %(name)s: %(message)s"
_DATE_FORMAT = "%Y-%m-%d %H:%M:%S"
_configured = False


def setup_logging(level: str = "INFO", *, console: bool = True, path: Path | None = None) -> None:
    """Configure root logging once; repeated calls only adjust the level."""
    global _configured
    env_level = os.environ.get("SLIDEBEAM_LOG")
    if env_level:
        level = env_level.upper()
    numeric = getattr(logging, level.upper(), logging.INFO)

    root = logging.getLogger()
    if _configured:
        root.setLevel(numeric)
        return

    root.setLevel(numeric)
    formatter = logging.Formatter(_FORMAT, datefmt=_DATE_FORMAT)

    if console:
        stream = logging.StreamHandler()
        stream.setFormatter(formatter)
        root.addHandler(stream)

    log_file = path or log_path()
    try:
        log_file.parent.mkdir(parents=True, exist_ok=True)
        file_handler = RotatingFileHandler(
            log_file, maxBytes=1_000_000, backupCount=3, encoding="utf-8", delay=True
        )
        file_handler.setFormatter(formatter)
        root.addHandler(file_handler)
    except OSError as exc:  # pragma: no cover - depends on host permissions
        logging.getLogger(__name__).warning("file logging disabled (%s): %s", log_file, exc)

    logging.getLogger("PIL").setLevel(logging.WARNING)
    _configured = True
