import json
import logging
from datetime import UTC, datetime
from typing import Any

from src.core.context import current_request_id
from src.core.security import is_sensitive_field, redact_sensitive

_RESERVED_ATTRS = frozenset(
    {
        "args",
        "asctime",
        "created",
        "exc_info",
        "exc_text",
        "filename",
        "funcName",
        "levelname",
        "levelno",
        "lineno",
        "module",
        "msecs",
        "message",
        "msg",
        "name",
        "pathname",
        "process",
        "processName",
        "relativeCreated",
        "stack_info",
        "taskName",
        "thread",
        "threadName",
    }
)


def _redact_args(args: Any) -> Any:
    if isinstance(args, dict):
        return redact_sensitive(args)
    if isinstance(args, tuple):
        return tuple(
            redact_sensitive(item) if isinstance(item, dict) else item for item in args
        )
    return args


class JsonFormatter(logging.Formatter):
    """One JSON object per line, with the request id and sensitive fields masked."""

    def format(self, record: logging.LogRecord) -> str:
        record.args = _redact_args(record.args)
        payload: dict[str, Any] = {
            "timestamp": datetime.now(UTC).isoformat(),
            "level": record.levelname,
            "logger": record.name,
            "message": record.getMessage(),
        }
        request_id = current_request_id()
        if request_id is not None:
            payload["request_id"] = request_id

        context = getattr(record, "context", None)
        if isinstance(context, dict):
            payload.update(redact_sensitive(context))
        for key, value in record.__dict__.items():
            if key in _RESERVED_ATTRS or key == "context" or key.startswith("_"):
                continue
            payload[key] = (
                "***" if is_sensitive_field(key) else redact_sensitive(value)
            )

        if record.exc_info:
            payload["exception"] = self.formatException(record.exc_info)
        return json.dumps(payload, ensure_ascii=False, default=str)


def configure_logging(level: str = "INFO") -> None:
    handler = logging.StreamHandler()
    handler.setFormatter(JsonFormatter())

    root = logging.getLogger()
    root.handlers.clear()
    root.addHandler(handler)
    root.setLevel(level.upper())

    for name in ("uvicorn", "uvicorn.error", "uvicorn.access"):
        uvicorn_logger = logging.getLogger(name)
        uvicorn_logger.handlers.clear()
        uvicorn_logger.propagate = True
