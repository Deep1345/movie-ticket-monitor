"""Structured logging: one JSON object per log line, each tagged with the request it belongs to.

A production log line looks like this (one line; spread out here to read):

    {"time": "2026-12-22T09:41:07.512Z", "level": "INFO", "logger": "alerts.services",
     "message": "record_change seed:show-123 created=False events=1 notifications=2",
     "request_id": "3f9c0a7e5b2d4c18", "showtime_id": 123, "event_keys": ["9ab0…"], ...}

Why JSON? Log tools (Render's log search, Grafana, Datadog…) can filter on fields like
request_id or level instead of guessing with text search. Locally, LOG_FORMAT=text keeps the
terminal readable: "INFO alerts.services [3f9c0a7e5b2d4c18] record_change ...".

The request id:
- RequestIDMiddleware (core/middleware.py) sets it at the start of each request, and
  bind_request_id() does the same for management commands;
- it lives in a ContextVar: a variable with a separate value per thread (and per async task),
  so two requests handled at the same time never see each other's id;
- install_record_factory() stamps it on every log record the moment the record is created, so
  *every* line written during the request carries it, whichever logger wrote it.
"""

import contextlib
import json
import logging
import re
import uuid
from contextvars import ContextVar
from datetime import UTC, datetime

NO_REQUEST = "-"  # the id on log lines written outside any request or command
_request_id = ContextVar("request_id", default=NO_REQUEST)

# What we accept from an incoming X-Request-ID header: 8-64 letters, digits, ".", "_" or "-".
# Anything else (too long, spaces, quotes, newlines that could fake log lines) is replaced.
VALID_REQUEST_ID = re.compile(r"^[A-Za-z0-9._-]{8,64}$")


def get_request_id():
    return _request_id.get()


def new_request_id(prefix=""):
    """A fresh random id, e.g. "3f9c0a7e5b2d4c18" or, with a prefix, "cmd-3f9c0a7e5b2d4c18"."""
    value = uuid.uuid4().hex[:16]
    return f"{prefix}-{value}" if prefix else value


@contextlib.contextmanager
def bind_request_id(value):
    """Use `value` as the request id for everything logged inside the `with` block."""
    token = _request_id.set(value)
    try:
        yield value
    finally:
        _request_id.reset(token)  # back to whatever it was before (usually "-")


def install_record_factory():
    """Make every new LogRecord carry the current request id (called once, at startup)."""
    original = logging.getLogRecordFactory()
    if getattr(original, "adds_request_id", False):
        return  # already installed

    def factory(*args, **kwargs):
        record = original(*args, **kwargs)
        record.request_id = _request_id.get()
        return record

    factory.adds_request_id = True
    logging.setLogRecordFactory(factory)


# Attributes every LogRecord has. Anything else on a record came from `extra={...}` and is
# written out as its own JSON field.
_STANDARD = set(vars(logging.LogRecord("x", 0, "x", 0, "x", None, None))) | {
    "message",
    "asctime",
    "request_id",
    "taskName",
}


class JSONFormatter(logging.Formatter):
    """Formats a record as one line of JSON."""

    def format(self, record):
        data = {
            "time": datetime.fromtimestamp(record.created, tz=UTC).isoformat(
                timespec="milliseconds"
            ),
            "level": record.levelname,
            "logger": record.name,
            "message": record.getMessage(),
            "request_id": getattr(record, "request_id", NO_REQUEST),
        }
        for key, value in vars(record).items():
            if key not in _STANDARD and not key.startswith("_"):
                data[key] = value
        if record.exc_info:
            data["exception"] = self.formatException(record.exc_info)
        # default=str: anything json can't write (dates, Decimals, objects) becomes text.
        return json.dumps(data, default=str, ensure_ascii=False)


class TextFormatter(logging.Formatter):
    """The readable local format: "INFO core.requests [3f9c0a7e5b2d4c18] GET /api/ 200 ..."."""

    def format(self, record):
        record.request_id = getattr(record, "request_id", NO_REQUEST)
        return super().format(record)
