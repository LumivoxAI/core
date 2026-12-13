"""Implementation details for :mod:`lumivox_core.logger`."""

from __future__ import annotations

import io
import sys
import copy
import json
import queue
import atexit
import logging
import threading
from typing import Any, Mapping, MutableMapping, cast
from pathlib import Path
from datetime import UTC, datetime
from importlib import import_module
from contextlib import ExitStack
from dataclasses import dataclass
from logging.handlers import RotatingFileHandler

import structlog
from rich.text import Text
from rich.syntax import Syntax
from rich.console import Console

from .logger import Logger, LogMode, LogLevel, LoggingConfig


class _Delivery(logging.Handler):
    """One bounded queue per failure domain. The worker owns sink cleanup."""

    def __init__(self, sinks: list[logging.Handler], capacity: int, timeout: float, name: str) -> None:
        super().__init__(min(sink.level for sink in sinks))
        self.sinks = sinks
        self.timeout = timeout
        self.records: queue.Queue[logging.LogRecord] = queue.Queue(capacity)
        self.worker = threading.Thread(target=self._run, name=name, daemon=True)
        self.dropped = 0

    def emit(self, record: logging.LogRecord) -> None:
        if threading.current_thread() is self.worker:
            return
        if not hasattr(record, "_logger"):
            record = copy.copy(record)
            record.__dict__["producer_context"] = structlog.contextvars.get_contextvars()
        try:
            self.records.put(record, block=bool(self.timeout), timeout=self.timeout)
        except (queue.Full, queue.ShutDown):
            self.dropped += 1

    def _run(self) -> None:
        try:
            while True:
                try:
                    record = self.records.get()
                except queue.ShutDown:
                    return
                for sink in self.sinks:
                    if record.levelno >= sink.level:
                        try:
                            sink.handle(record)
                        except Exception:
                            # Never feed a delivery failure back through the root logger.
                            self.dropped += 1
                self.records.task_done()
        finally:
            for sink in self.sinks:
                sink.close()

    def stop(self) -> None:
        self.records.shutdown()
        self.worker.join(timeout=5)
        if self.worker.is_alive():
            self.records.shutdown(immediate=True)
            print(f"{self.worker.name}: shutdown timed out; pending logs discarded", file=sys.stderr)
        if self.dropped:
            print(f"{self.worker.name}: {self.dropped} log deliveries dropped", file=sys.stderr)
        self.close()


class _RichRenderer:
    """Render a structured event for an interactive terminal."""

    _LEVEL_STYLES = {
        "debug": "dim blue",
        "info": "green",
        "warning": "yellow",
        "error": "red bold",
        "critical": "red bold reverse",
    }

    def __call__(self, _: Any, __: str, event_dict: MutableMapping[str, Any]) -> str:
        timestamp = str(event_dict.pop("timestamp", ""))
        level = str(event_dict.pop("level", "info"))
        event = str(event_dict.pop("event", ""))
        logger_name = event_dict.pop("logger", None)
        exception = event_dict.pop("exception", None)

        buffer = io.StringIO()
        console = Console(file=buffer, force_terminal=True, width=120)
        prefix = Text(timestamp, style="dim cyan")
        prefix.append(" ")
        prefix.append(f"{level.upper():8}", style=self._LEVEL_STYLES.get(level, "white"))
        prefix.append(" ")
        prefix.append(event, style="bold white")
        if logger_name:
            prefix.append(f" [{logger_name}]", style="dim")
        console.print(prefix)

        for key, value in event_dict.items():
            if isinstance(value, (dict, list, tuple)):
                try:
                    rendered = json.dumps(value, indent=2, ensure_ascii=False, default=str)
                except (TypeError, ValueError):
                    rendered = str(value)
                console.print(Text(f"  {key}:", style="cyan"))
                console.print(
                    Syntax(
                        rendered,
                        "json",
                        theme="monokai",
                        line_numbers=False,
                        word_wrap=True,
                        background_color="default",
                    )
                )
            else:
                line = Text(f"  {key} = ", style="cyan")
                line.append(str(value), style="yellow")
                console.print(line)

        if exception:
            console.print(Text(str(exception), style="red"))

        return buffer.getvalue().rstrip("\n")


def _redact_value(value: Any, redacted_keys: frozenset[str]) -> Any:
    if isinstance(value, Mapping):
        return {
            key: "[REDACTED]"
            if str(key).lower().replace("-", "_") in redacted_keys
            else _redact_value(item, redacted_keys)
            for key, item in value.items()
        }
    if isinstance(value, list):
        return [_redact_value(item, redacted_keys) for item in value]
    if isinstance(value, tuple):
        return tuple(_redact_value(item, redacted_keys) for item in value)
    return value


def _redact_processor(redacted_keys: frozenset[str]) -> structlog.types.Processor:
    redacted_keys = frozenset(key.lower().replace("-", "_") for key in redacted_keys)

    def redact(_: Any, __: str, event_dict: MutableMapping[str, Any]) -> dict[str, Any]:
        return cast(dict[str, Any], _redact_value(event_dict, redacted_keys))

    return redact


def _renderer_processors(renderer: structlog.types.Processor) -> list[structlog.types.Processor]:
    return [
        structlog.processors.format_exc_info,
        structlog.stdlib.ProcessorFormatter.remove_processors_meta,
        renderer,
    ]


@dataclass(slots=True)
class _LoggingState:
    config: LoggingConfig
    cleanup: ExitStack


_state: _LoggingState | None = None
_state_lock = threading.RLock()
_atexit_registered = False


def _normalize_level(level: LogLevel) -> int:
    if isinstance(level, int):
        return level
    normalized = logging.getLevelName(level.upper())
    if not isinstance(normalized, int):
        raise ValueError(f"Unknown log level: {level!r}")
    return normalized


def _foreign_event(_: Any, __: str, event: MutableMapping[str, Any]) -> MutableMapping[str, Any]:
    record = event["_record"]
    for key, value in record.producer_context.items():
        event.setdefault(key, value)
    event["logger"] = record.name
    event["timestamp"] = datetime.fromtimestamp(record.created, UTC).isoformat().replace("+00:00", "Z")
    if record.stack_info:
        event.pop("stack_info", None)
        event["stack"] = record.stack_info
    return event


def _make_formatter(
    mode: LogMode,
    redacted_keys: frozenset[str],
    *,
    terminal: bool,
) -> structlog.stdlib.ProcessorFormatter:
    if terminal and mode is LogMode.DEV:
        renderer: structlog.types.Processor = _RichRenderer()
    elif terminal and mode is LogMode.DEBUG:
        renderer = structlog.processors.JSONRenderer(indent=2, ensure_ascii=False, default=str)
    else:
        renderer = structlog.processors.JSONRenderer(ensure_ascii=False, default=str)

    foreign_pre_chain: list[structlog.types.Processor] = [
        _foreign_event,
        structlog.processors.add_log_level,
        _redact_processor(redacted_keys),
    ]
    return structlog.stdlib.ProcessorFormatter(
        processors=_renderer_processors(renderer),
        foreign_pre_chain=foreign_pre_chain,
    )


class _LokiSink(logging.Handler):
    def __init__(self, url: str, tags: dict[str, str], level: int) -> None:
        try:
            emitter = import_module("logging_loki.emitter")
        except ImportError as error:
            raise RuntimeError("Loki logging requires the 'python-logging-loki-v2' package.") from error
        super().__init__(level)
        self.emitter = emitter.LokiEmitterV1(url, tags)

    def emit(self, record: logging.LogRecord) -> None:
        emitter = self.emitter
        payload = emitter.build_payload(record, self.format(record))
        response = emitter.session.post(emitter.url, json=payload, headers=emitter.headers, timeout=3)
        if response.status_code != emitter.success_response_code:
            raise RuntimeError(f"Loki returned HTTP {response.status_code}")

    def close(self) -> None:
        self.emitter.close()
        super().close()


def _start_delivery(
    cleanup: ExitStack, sinks: list[logging.Handler], size: int, timeout: float, name: str
) -> _Delivery:
    delivery = _Delivery(sinks, size, timeout, name)
    delivery.worker.start()
    cleanup.callback(delivery.stop)
    return delivery


def _start_local(config: LoggingConfig, mode: LogMode, level: int, cleanup: ExitStack, pending: ExitStack) -> _Delivery:
    handlers: list[logging.Handler] = []
    if config.console:
        console_handler = logging.StreamHandler(sys.stdout)
        pending.callback(console_handler.close)
        console_handler.setLevel(level)
        console_handler.setFormatter(_make_formatter(mode, config.redacted_keys, terminal=True))
        handlers.append(console_handler)

    if config.file:
        if config.file.max_bytes <= 0:
            raise ValueError("file.max_bytes must be positive")
        if config.file.backup_count < 0:
            raise ValueError("file.backup_count cannot be negative")
        path = Path(config.file.path)
        path.parent.mkdir(parents=True, exist_ok=True)
        file_handler = RotatingFileHandler(
            path,
            maxBytes=config.file.max_bytes,
            backupCount=config.file.backup_count,
            encoding="utf-8",
        )
        pending.callback(file_handler.close)
        file_level = level if config.file.level is None else _normalize_level(config.file.level)
        file_handler.setLevel(file_level)
        file_handler.setFormatter(_make_formatter(mode, config.redacted_keys, terminal=False))
        handlers.append(file_handler)

    delivery = _start_delivery(cleanup, handlers, config.queue_size, config.local_queue_timeout, "core-local")
    pending.pop_all()
    return delivery


def _start_deliveries(config: LoggingConfig, mode: LogMode, level: int, cleanup: ExitStack) -> list[_Delivery]:
    deliveries = []
    with ExitStack() as pending:
        if config.console or config.file:
            deliveries.append(_start_local(config, mode, level, cleanup, pending))
        if config.loki:
            tags = {"application": config.application, "environment": mode.value, **config.loki.labels}
            threshold = level if config.loki.level is None else _normalize_level(config.loki.level)
            sink = _LokiSink(config.loki.url, tags, threshold)
            pending.callback(sink.close)
            sink.setFormatter(_make_formatter(mode, config.redacted_keys, terminal=False))
            deliveries.append(_start_delivery(cleanup, [sink], config.queue_size, 0, "core-loki"))
            pending.pop_all()
    if not deliveries:
        raise ValueError("At least one logging sink must be configured.")
    return deliveries


def _configure_logging(config: LoggingConfig) -> None:
    """Configure the process-wide logging pipeline exactly once."""

    global _atexit_registered, _state
    if not config.application:
        raise ValueError("application must not be empty")
    if config.queue_size <= 0:
        raise ValueError("queue_size must be positive")
    if not 0 <= config.local_queue_timeout <= threading.TIMEOUT_MAX:
        raise ValueError("Invalid local_queue_timeout")
    mode = LogMode(config.mode)
    level = _normalize_level(config.level)

    with _state_lock, ExitStack() as cleanup:
        if _state is not None:
            raise RuntimeError("Logging is already configured. Call shutdown_logging() before reconfiguring.")

        deliveries = _start_deliveries(config, mode, level, cleanup)
        if structlog.is_configured():
            cleanup.callback(structlog.configure, **structlog.get_config())
        else:
            cleanup.callback(structlog.reset_defaults)
        cleanup.callback(logging.setLoggerClass, logging.getLoggerClass())
        structlog.configure(
            context_class=dict,
            processors=[
                structlog.stdlib.filter_by_level,
                structlog.contextvars.merge_contextvars,
                structlog.stdlib.add_logger_name,
                structlog.processors.add_log_level,
                structlog.processors.TimeStamper(fmt="iso", utc=True),
                structlog.processors.StackInfoRenderer(),
                _redact_processor(config.redacted_keys),
                structlog.processors.format_exc_info,
                structlog.stdlib.ProcessorFormatter.wrap_for_formatter,
            ],
            logger_factory=structlog.stdlib.LoggerFactory(),
            wrapper_class=structlog.stdlib.BoundLogger,
            cache_logger_on_first_use=True,
        )

        root = logging.getLogger()
        cleanup.callback(root.setLevel, root.level)
        for handler in reversed(root.handlers[:]):
            root.removeHandler(handler)
            cleanup.callback(root.addHandler, handler)
        root.setLevel(min(level, *(delivery.level for delivery in deliveries)))
        for delivery in deliveries:
            root.addHandler(delivery)
            cleanup.callback(root.removeHandler, delivery)
        for name in config.noisy_loggers:
            logger = logging.getLogger(name)
            cleanup.callback(logger.setLevel, logger.level)
            logger.setLevel(logging.WARNING)

        if not _atexit_registered:
            atexit.register(_shutdown_logging)
            _atexit_registered = True
        _state = _LoggingState(config, cleanup.pop_all())


def _get_logger(**initial_context: Any) -> Logger:
    """Return an application logger with immutable bound context."""

    with _state_lock:
        if _state is None:
            raise RuntimeError("Logging is not configured. Call configure_logging() in the application entrypoint.")
        context = {**initial_context, "application": _state.config.application}
        return cast(Logger, structlog.get_logger(_state.config.application).bind(**context))


def _shutdown_logging() -> None:
    """Flush queued records and release configured sinks."""

    global _state
    with _state_lock:
        if _state is None:
            return
        state = _state
        _state = None

        state.cleanup.close()
