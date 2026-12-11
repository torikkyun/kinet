import json
import logging

from src.core.context import (
    RequestContext,
    reset_request_context,
    set_request_context,
)
from src.core.logging import JsonFormatter


def _record(message: str, args=()) -> logging.LogRecord:
    return logging.LogRecord(
        name="kinet.test",
        level=logging.INFO,
        pathname=__file__,
        lineno=1,
        msg=message,
        args=args,
        exc_info=None,
    )


def test_json_formatter_includes_request_id_and_redacts_fields():
    token = set_request_context(RequestContext(request_id="req-123"))
    try:
        record = _record(
            "login %s",
            ({"email": "a@example.com", "password": "hunter2"},),
        )
        record.context = {"kind": "auth", "smtp_password": "provider-secret"}
        record.password = "hunter2-top-level"
        record.private_key = "private-key-material"
        payload = json.loads(JsonFormatter().format(record))
    finally:
        reset_request_context(token)

    assert payload["request_id"] == "req-123"
    assert payload["level"] == "INFO"
    assert payload["kind"] == "auth"
    assert payload["smtp_password"] == "***"
    assert payload["password"] == "***"
    assert payload["private_key"] == "***"
    assert "hunter2" not in json.dumps(payload)
    assert "provider-secret" not in json.dumps(payload)
    assert "private-key-material" not in json.dumps(payload)
