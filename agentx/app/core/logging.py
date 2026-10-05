"""Structured JSON logging with an in-process, per-task log capture sink.

Every orchestrator node transition and agent call emits a record carrying
``task_id`` / ``agent_id``. Records are written to stdout as JSON and captured
so ``GET /logs/{task_id}`` can return the full hand-off trace.
"""

from __future__ import annotations

import json
import logging
import threading
from datetime import datetime, timezone
from typing import Any

from app.config import get_settings
from app.api.schemas import LogEntry

_LOGGER_NAME = "agentx"
_configured = False
_config_lock = threading.Lock()


class JsonFormatter(logging.Formatter):
    """Render log records as single-line JSON objects."""

    def format(self, record: logging.LogRecord) -> str:
        payload: dict[str, Any] = {
            "timestamp": datetime.fromtimestamp(
                record.created, tz=timezone.utc
            ).isoformat(),
            "level": record.levelname,
            "logger": record.name,
            "message": record.getMessage(),
        }
        for key in ("event", "task_id", "agent_id", "node"):
            value = getattr(record, key, None)
            if value is not None:
                payload[key] = value
        extra = getattr(record, "extra_fields", None)
        if isinstance(extra, dict):
            payload.update(extra)
        if record.exc_info:
            payload["exception"] = self.formatException(record.exc_info)
        return json.dumps(payload, default=str)


class TaskLogStore:
    """Thread-safe ring buffer of structured log entries, keyed by task_id."""

    def __init__(self, max_entries: int = 1000) -> None:
        self._max_entries = max_entries
        self._logs: dict[str, list[LogEntry]] = {}
        self._lock = threading.RLock()

    def add(
        self,
        *,
        event: str,
        task_id: str | None = None,
        agent_id: str | None = None,
        level: str = "INFO",
        message: str = "",
        data: dict[str, Any] | None = None,
        timestamp: datetime | None = None,
    ) -> None:
        if not task_id:
            return
        entry = LogEntry(
            task_id=task_id,
            timestamp=timestamp or datetime.now(timezone.utc),
            level=level,
            event=event,
            agent_id=agent_id,
            message=message or event,
            data=data or {},
        )
        with self._lock:
            entries = self._logs.setdefault(task_id, [])
            entries.append(entry)
            if len(entries) > self._max_entries:
                del entries[: len(entries) - self._max_entries]

    def list(self, task_id: str) -> list[LogEntry]:
        with self._lock:
            return list(self._logs.get(task_id, []))

    def clear(self, task_id: str | None = None) -> None:
        with self._lock:
            if task_id is None:
                self._logs.clear()
            else:
                self._logs.pop(task_id, None)


_task_log_store = TaskLogStore()


def get_task_log_store() -> TaskLogStore:
    return _task_log_store


def configure_logging() -> logging.Logger:
    """Configure root JSON logging once and return the framework logger."""

    global _configured
    with _config_lock:
        if not _configured:
            settings = get_settings()
            level = getattr(logging, settings.LOG_LEVEL.upper(), logging.INFO)
            root = logging.getLogger()
            root.setLevel(level)
            # Client polling produces a request line per poll; keep stdout
            # focused on framework events unless HTTP debugging is requested.
            for noisy in ("httpx", "httpx2", "httpcore", "httpcore2"):
                logging.getLogger(noisy).setLevel(logging.WARNING)
            handler = logging.StreamHandler()
            handler.setFormatter(JsonFormatter())
            root.addHandler(handler)
            _configured = True
    return logging.getLogger(_LOGGER_NAME)


def get_logger(name: str | None = None) -> logging.Logger:
    """Return a child logger of the framework logger."""

    configure_logging()
    if not name or name == _LOGGER_NAME:
        return logging.getLogger(_LOGGER_NAME)
    return logging.getLogger(f"{_LOGGER_NAME}.{name}")


def log_event(
    event: str,
    *,
    task_id: str | None = None,
    agent_id: str | None = None,
    level: str = "INFO",
    logger: logging.Logger | None = None,
    **fields: Any,
) -> None:
    """Emit one structured event; ``fields`` land in the JSON payload."""

    # Capture independently of the configured log level: the task trace must
    # always be retrievable even when stdout logging is set to WARNING+.
    _task_log_store.add(
        event=event,
        task_id=task_id,
        agent_id=agent_id,
        level=level,
        message=event,
        data=fields,
    )
    log = logger or get_logger()
    log.log(
        getattr(logging, level.upper(), logging.INFO),
        event,
        extra={
            "event": event,
            "task_id": task_id,
            "agent_id": agent_id,
            "extra_fields": fields,
        },
    )
