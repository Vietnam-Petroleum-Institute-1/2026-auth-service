"""structlog setup — JSON lines to stdout and logs/application/app.jsonl.

`request_id` is bound into structlog's contextvars by the request middleware, so every log line
emitted while handling a request carries it without passing it around.
"""

import logging
import sys
from logging.handlers import RotatingFileHandler

import structlog

from src.core.config import get_settings

SERVICE_NAME = "canvas-backend"


def configure_logging() -> None:
    settings = get_settings()
    app_log_dir = settings.log_dir / "application"
    app_log_dir.mkdir(parents=True, exist_ok=True)

    handlers: list[logging.Handler] = [
        logging.StreamHandler(sys.stdout),
        RotatingFileHandler(
            app_log_dir / "app.jsonl", maxBytes=5_000_000, backupCount=3, encoding="utf-8"
        ),
    ]
    logging.basicConfig(format="%(message)s", level=logging.INFO, handlers=handlers, force=True)
    structlog.configure(
        processors=[
            structlog.contextvars.merge_contextvars,
            structlog.processors.add_log_level,
            structlog.processors.TimeStamper(fmt="iso", utc=True),
            _add_service,
            structlog.processors.format_exc_info,
            structlog.processors.JSONRenderer(),
        ],
        logger_factory=structlog.stdlib.LoggerFactory(),
        cache_logger_on_first_use=True,
    )


def _add_service(
    _logger: object, _method: str, event_dict: structlog.typing.EventDict
) -> structlog.typing.EventDict:
    event_dict.setdefault("service", SERVICE_NAME)
    return event_dict


logger = structlog.get_logger()
