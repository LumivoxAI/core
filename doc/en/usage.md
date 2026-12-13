[Contents](README.md) · [Русский](../ru/usage.md)

# Using structured logging

## Application and library boundaries

Configure once at startup, before starting producers. Core replaces Python's root
handlers and configures `structlog`. If a framework owns logging, coordinate setup
rather than installing two competing configurations. Give libraries a `Logger`;
let them bind context without configuring or shutting down the application.

```python
import logging

from lumivox_core.logger import (
    Logger, LoggingConfig, LogMode, RotatingFileConfig,
    configure_logging, get_logger, shutdown_logging,
)


def process(log: Logger) -> None:
    job = log.bind(job_id=17)
    job.debug("input_received", headers={"X-API-Key": "demo"})
    try:
        int("invalid")
    except ValueError:
        job.exception("invalid_input")


config = LoggingConfig(
    application="worker",
    mode=LogMode.DEV,
    file=RotatingFileConfig("logs/worker.jsonl", level="DEBUG"),
    local_queue_timeout=0.05,
)
configure_logging(config)
try:
    process(get_logger(component="parser"))
    logging.getLogger("scheduler").info("processed %d jobs", 1)
finally:
    shutdown_logging()
```

The file contains all three records. The console omits `input_received` because
its threshold is `INFO`. The two parser events carry `component` and `job_id`;
the standard logger's message is `processed 1 jobs`, not a structured count.

## Event data and secrets

Bound JSON events normally include `event`, `application`, `logger`, `level`,
`timestamp` (ISO UTC) and context or call fields. Exceptions can add `exception`
with traceback text. Standard logging records that propagate to root preserve
producer context and creation time but may lack `application`.

Matching values become `[REDACTED]` even in mappings inside lists and tuples.
Comparison lowercases keys and replaces hyphens with underscores, preserving the
original key: `X-API-Key` matches `x_api_key`, but `access_token` does not match `token`.
Passing `redacted_keys` replaces the defaults. To extend them before configuration:

```python
from dataclasses import replace

config = replace(config, redacted_keys=config.redacted_keys | {"access_token"})
```

Keep secrets out of event strings, interpolated messages, URLs, exception text,
object representations and Loki labels. Key matching cannot sanitize free text.

## Choosing destinations

- **stdout**: `LogMode.DEV` uses Rich, `DEBUG` indents JSON, `PROD` emits one JSON line.
  Mode changes presentation, not severity. Set `level="DEBUG"` for debug messages.
- **File**: parent directories are created automatically. Rotation uses bytes;
  `backup_count=0` disables rollover, not storage. File output is UTF-8.
- **Loki**: install `uv add "lumivox-core[loki] @ git+https://github.com/LumivoxAI/core.git@master"`.
  Set `LOKI_PUSH_URL` in the application
  environment to your push endpoint (typically ending in `/loki/api/v1/push`).
  Use this configuration instead of the earlier one for stdout plus remote warnings:

```python
import os

from lumivox_core.logger import LoggingConfig, LokiConfig

config = LoggingConfig(
    application="worker",
    loki=LokiConfig(url=os.environ["LOKI_PUSH_URL"], labels={"region": "eu"}, level="WARNING"),
)
```

Loki uses version `1` and tags `application` and `environment` (mode value).
Custom labels override matching tags. File and Loki always use single-line JSON;
non-ASCII text is preserved and unsupported values fall back to `str`.

## Missing events and shutdown

1. Check named logger levels and propagation. Core sets [noisy loggers](api.md) to `WARNING`.
   Root takes the minimum of the default and explicit destination levels even if stdout is off.
   Each queue admits records at its lowest sink level; each sink filters again.
2. Check stderr at shutdown for queue drops and uncaught sink errors. Console and file
   share one queue; Loki has its own. Each holds `queue_size` records. A full queue
   drops the new event for that group. Only the local queue may wait for space:
   `0.05` allows up to 50 ms per enqueue. Loki never waits for space; its three-second
   HTTP connect/read timeout is not a total deadline.
3. Stop and join producers, then call `shutdown_logging()` even though an exit hook exists.
   Shutdown restores previous handlers, levels, logger class and `structlog` settings.
   It waits up to five seconds per worker before discarding pending records; in-flight I/O
   may finish later. Delivery is best effort, not a durable audit trail.
