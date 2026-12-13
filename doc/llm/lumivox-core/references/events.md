# Integrate the caller

Imports are inert. Configure once before producers start; this replaces root handlers
and configures structlog. Join producers before leaving the try block.

```python
from lumivox_core.logger import LoggingConfig, configure_logging, get_logger, shutdown_logging

configure_logging(LoggingConfig(application="orders"))
try:
    log = get_logger(request_id="req-42")
    log.info("order_created", order_id=17)
finally:
    shutdown_logging()
```

`configure_logging(config: LoggingConfig) -> None` rejects a second active setup.
`get_logger(**initial_context: Any) -> Logger` requires active setup; both violations
raise `RuntimeError`. Configured `application` overrides initial context only.
`shutdown_logging() -> None` restores process settings and is safe when inactive.
Acquire fresh loggers after restarting. Do not rely solely on the exit hook.

Accept the `Logger` protocol in reusable code. Keep the result of `bind(**new_values: Any) -> Self`;
the original is unchanged. Methods `debug`, `info`, `warning`, `error`, `critical`,
`exception` take `(event: str, **kwargs: Any) -> None`. Use `exception` inside `except`.
Pass fields by keyword, not positional formatting args. Avoid overwriting `application`.
Expect `event`, `application`, `logger`, `level`, ISO UTC `timestamp`, context and event
fields; `exception` can contain traceback text. Propagated stdlib records preserve
producer context and time but may omit `application`; interpolation produces text, not fields.

Matching mapping values become `[REDACTED]` recursively through mappings, lists and tuples.
Keys retain spelling; compare lowercase with `-` replaced by `_`. `X-API-Key` matches
`x_api_key`; `access_token` does not match `token`. Extend rather than replace defaults:

```python
from dataclasses import replace

config = LoggingConfig(application="orders")
config = replace(config, redacted_keys=config.redacted_keys | {"access_token"})
```

Never rely on masking for text, URLs, tracebacks, object representations or labels.
Verify with a synthetic nested value and an adjacent safe field in parsed JSON after shutdown.
