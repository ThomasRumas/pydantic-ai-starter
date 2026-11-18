"""One logging setup for the app and uvicorn: same console format, same feed for the logs screen."""

from __future__ import annotations

import logging

from uvicorn.logging import DefaultFormatter

from src.infrastructure.observability.log_hub import ContextFilter, LogHub

APP_LOGGER = "src"
UVICORN_LOGGERS = ("uvicorn.error", "uvicorn.access")
CONSOLE_FORMAT = "%(levelprefix)s %(name)s - %(message)s%(context)s"


def configure_logging(level: str, hub: LogHub) -> None:
    """Idempotent: calling it again replaces the handlers it installed before."""
    console = logging.StreamHandler()
    console.setFormatter(DefaultFormatter(CONSOLE_FORMAT))
    console.addFilter(ContextFilter())
    app_logger = logging.getLogger(APP_LOGGER)
    app_logger.handlers = [console, hub]
    app_logger.setLevel(level.upper())
    app_logger.propagate = False
    for name in UVICORN_LOGGERS:
        uvicorn_logger = logging.getLogger(name)
        uvicorn_logger.handlers = [h for h in uvicorn_logger.handlers if not isinstance(h, LogHub)]
        uvicorn_logger.addHandler(hub)
