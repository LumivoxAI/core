from __future__ import annotations

import io
import json
import logging
import tempfile
import unittest
import threading
from typing import Any
from pathlib import Path
from datetime import UTC, datetime
from contextlib import redirect_stdout
from concurrent.futures import ThreadPoolExecutor

import structlog

from lumivox_core.logger import (
    LogMode,
    LoggingConfig,
    RotatingFileConfig,
    get_logger,
    shutdown_logging,
    configure_logging,
)


class LoggingTests(unittest.TestCase):
    def setUp(self) -> None:
        self.directory = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.path = self.directory / "application.log"
        self.addCleanup(shutdown_logging)

    def _configure_file(self) -> None:
        configure_logging(LoggingConfig(application="test-app", console=False, file=RotatingFileConfig(self.path)))

    def _read_events(self) -> list[dict[str, Any]]:
        shutdown_logging()
        return [json.loads(line) for line in self.path.read_text(encoding="utf-8").splitlines()]

    def test_bound_context_and_redaction_are_written_as_json(self) -> None:
        self._configure_file()
        logger = get_logger(application="caller", request_id="request-1")
        logger.bind(component="worker").info(
            "work_completed", authorization="Bearer secret", payload={"token": "hidden", "access_token": "public"}
        )
        logger.info("request_finished")

        event, parent = self._read_events()
        self.assertEqual(event["event"], "work_completed")
        self.assertEqual(event["application"], "test-app")
        self.assertEqual(event["request_id"], "request-1")
        self.assertEqual(event["component"], "worker")
        self.assertEqual(event["authorization"], "[REDACTED]")
        self.assertEqual(event["payload"], {"token": "[REDACTED]", "access_token": "public"})
        self.assertEqual(parent["event"], "request_finished")
        self.assertEqual(parent["request_id"], "request-1")
        self.assertNotIn("component", parent)

    def test_exception_contains_traceback(self) -> None:
        self._configure_file()
        try:
            raise ValueError("expected failure")
        except ValueError:
            get_logger().exception("operation_failed")

        (event,) = self._read_events()
        self.assertEqual(event["event"], "operation_failed")
        self.assertIn("Traceback", event["exception"])
        self.assertIn("ValueError: expected failure", event["exception"])

    def test_file_level_can_be_more_verbose_than_default_level(self) -> None:
        with redirect_stdout(io.StringIO()) as console:
            configure_logging(LoggingConfig(application="test-app", file=RotatingFileConfig(self.path, level="debug")))
            logger = get_logger()
            logger.debug("debug_event")
            logger.info("visible")
            events = self._read_events()

        self.assertEqual([(e["level"], e["event"]) for e in events], [("debug", "debug_event"), ("info", "visible")])
        (line,) = console.getvalue().splitlines()
        self.assertEqual(json.loads(line)["event"], "visible")

    def test_debug_mode_indents_only_console_json(self) -> None:
        with redirect_stdout(io.StringIO()) as console:
            configure_logging(
                LoggingConfig(application="test-app", mode=LogMode.DEBUG, file=RotatingFileConfig(self.path))
            )
            get_logger().debug("below_threshold")
            get_logger().info("готово")
            (event,) = self._read_events()

        self.assertEqual(event["event"], "готово")
        self.assertIn("готово", self.path.read_text(encoding="utf-8"))
        self.assertEqual(json.loads(console.getvalue()), event)
        self.assertRegex(console.getvalue(), r'\n[ \t]+"')

    def test_http_header_variants_are_redacted(self) -> None:
        self._configure_file()
        get_logger().info(
            "httpx_response",
            headers={"Set-Cookie": "session=secret", "X-API-Key": "secret-key", "Accept": "text/plain"},
        )

        (event,) = self._read_events()
        self.assertEqual(
            event["headers"], {"Set-Cookie": "[REDACTED]", "X-API-Key": "[REDACTED]", "Accept": "text/plain"}
        )

    def test_custom_redaction_replaces_defaults_inside_sequences(self) -> None:
        configure_logging(
            LoggingConfig(
                application="test-app",
                console=False,
                file=RotatingFileConfig(self.path),
                redacted_keys=frozenset({"Private-ID"}),
            )
        )
        get_logger().info("batch", rows=[({"private_id": "hidden", "token": "public"},)])

        (event,) = self._read_events()
        self.assertEqual(event["rows"], [[{"private_id": "[REDACTED]", "token": "public"}]])

    def test_file_rotation_keeps_configured_number_of_backups(self) -> None:
        configure_logging(
            LoggingConfig(
                application="test-app",
                console=False,
                file=RotatingFileConfig(self.path, max_bytes=200, backup_count=2),
            )
        )
        logger = get_logger()
        for index in range(10):
            logger.info("large_event", index=index, payload="x" * 200)
        shutdown_logging()

        for suffix, expected in [("", 9), (".1", 8), (".2", 7)]:
            with self.subTest(suffix=suffix):
                path = self.path.with_name(self.path.name + suffix)
                self.assertEqual(json.loads(path.read_text(encoding="utf-8"))["index"], expected)
        self.assertFalse(self.path.with_name("application.log.3").exists())

    def test_configuration_is_process_wide(self) -> None:
        self._configure_file()
        with self.assertRaisesRegex(RuntimeError, "already configured"):
            configure_logging(LoggingConfig(application="other-app"))
        get_logger().info("still_active")
        (event,) = self._read_events()
        self.assertEqual(event["application"], "test-app")
        self.assertEqual(event["event"], "still_active")

    def test_get_logger_requires_active_configuration(self) -> None:
        with self.assertRaises(RuntimeError):
            get_logger()
        self._configure_file()
        get_logger().info("active")
        (event,) = self._read_events()
        self.assertEqual(event["event"], "active")
        with self.assertRaises(RuntimeError):
            get_logger()

    def test_threaded_logging_delivers_every_record(self) -> None:
        configure_logging(
            LoggingConfig(
                application="test-app",
                console=False,
                queue_size=2,
                local_queue_timeout=1,
                file=RotatingFileConfig(self.path),
            )
        )

        start = threading.Barrier(4, timeout=5)

        def write_events(worker: int) -> None:
            start.wait()
            logger = get_logger(worker=worker)
            for index in range(25):
                logger.info("thread_event", index=index)

        with ThreadPoolExecutor(max_workers=4) as pool:
            for future in [pool.submit(write_events, worker) for worker in range(4)]:
                future.result()

        actual = [(event["worker"], event["index"]) for event in self._read_events()]
        self.assertCountEqual(actual, [(worker, index) for worker in range(4) for index in range(25)])

    def test_failed_configuration_restores_process_state(self) -> None:
        root = logging.getLogger()
        original = (root.handlers[:], root.level, logging.getLoggerClass(), structlog.get_config())
        with self.assertRaises(OSError) as failure:
            configure_logging(LoggingConfig(application="broken", file=RotatingFileConfig(self.directory)))
        self.assertEqual(failure.exception.filename, str(self.directory))
        self.assertEqual((root.handlers, root.level, logging.getLoggerClass(), structlog.get_config()), original)
        configure_logging(LoggingConfig(application="retry"))
        shutdown_logging()
        self.assertEqual((root.handlers, root.level, logging.getLoggerClass(), structlog.get_config()), original)

    def test_shutdown_restores_existing_logging_configuration(self) -> None:
        noisy = logging.getLogger("test.noisy")
        self.addCleanup(noisy.setLevel, noisy.level)
        noisy.setLevel(logging.DEBUG)
        if structlog.is_configured():
            self.addCleanup(structlog.configure, **structlog.get_config())
        else:
            self.addCleanup(structlog.reset_defaults)
        structlog.configure(cache_logger_on_first_use=False)
        original = structlog.get_config()
        self.addCleanup(shutdown_logging)
        configure_logging(LoggingConfig(application="test-app", noisy_loggers=(noisy.name,)))
        self.assertEqual(noisy.level, logging.WARNING)
        shutdown_logging()
        self.assertEqual(noisy.level, logging.DEBUG)
        self.assertTrue(structlog.is_configured())
        self.assertEqual(structlog.get_config(), original)

    def test_stdlib_preserves_producer_context(self) -> None:
        self._configure_file()
        logger = logging.getLogger("third_party")
        record = logger.makeRecord(logger.name, logging.WARNING, __file__, 1, "request %s", ("finished",), None)
        record.created = 946684800.0
        with structlog.contextvars.bound_contextvars(request_id="req", token="private"):
            logger.handle(record)
        logger.warning("next request")

        event, following = self._read_events()
        self.assertEqual(event["event"], "request finished")
        self.assertEqual(event["logger"], "third_party")
        self.assertEqual(datetime.fromisoformat(event["timestamp"]), datetime(2000, 1, 1, tzinfo=UTC))
        self.assertEqual(event["request_id"], "req")
        self.assertEqual(event["token"], "[REDACTED]")
        self.assertEqual(following["event"], "next request")
        self.assertNotIn("request_id", following)
        self.assertNotIn("token", following)


if __name__ == "__main__":
    unittest.main()
