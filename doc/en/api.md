[Contents](README.md) · [Русский](../ru/api.md)

# Python API

Import all nine public names from `lumivox_core.logger`, not `lumivox_core`.

- `configure_logging(config: LoggingConfig) -> None` starts process-wide delivery.
- `get_logger(**initial_context: Any) -> Logger` requires active logging. The configured
  `application` wins here, but later bindings or event fields can override it.
- `shutdown_logging() -> None` stops delivery; harmless when inactive. Acquire fresh loggers after restarting.
- `Logger` is a protocol. `bind(**new_values: Any) -> Self` returns a new logger.
  `debug`, `info`, `warning`, `error`, `critical`, `exception` each take
  `(event: str, **kwargs: Any) -> None`. Use `exception` inside an exception handler.
- `LogLevel = int | str`: integers pass through; string names are uppercased and resolved by Python logging.
- `LogMode` is a `StrEnum`: `DEV = "dev"`, `DEBUG = "debug"`, `PROD = "prod"`. Pass enum members.

## LoggingConfig

All three configurations are frozen, slotted dataclasses. Nested mappings can still change.
Fields are in constructor order; prefer keywords for optional arguments.

| Field | Type | Default |
| --- | --- | --- |
| `application` | `str` | required, nonempty |
| `mode` | `LogMode` | `LogMode.PROD` |
| `level` | `LogLevel` | `logging.INFO` |
| `console` | `bool` | `True` |
| `file` | `RotatingFileConfig` or `None` | `None` |
| `loki` | `LokiConfig` or `None` | `None` |
| `queue_size` | `int` | `10_000` |
| `noisy_loggers` | `tuple[str, ...]` | `hpack`, `httpx`, `httpcore`, `openai`, `urllib3`, `watchfiles` |
| `redacted_keys` | `frozenset[str]` | `api_key`, `authorization`, `cookie`, `password`, `secret`, `set_cookie`, `token`, `x_api_key` |
| `local_queue_timeout` | `float` | `0.0` |

`local_queue_timeout` is in seconds, from zero through `threading.TIMEOUT_MAX`.
Use `noisy_loggers=()` to disable the default named logger overrides.

## Destination constructors

```text
RotatingFileConfig(path: str | Path, max_bytes: int = 50 * 1024 * 1024,
                   backup_count: int = 5, level: LogLevel | None = None)
LokiConfig(url: str, labels: Mapping[str, str] = ..., level: LogLevel | None = None)
```

`labels` defaults to a fresh empty dictionary. Both destinations inherit `level` when set to `None`.

## Errors at configuration time

Validation runs during setup, not dataclass construction.

- `ValueError`: empty application, invalid mode or level name, no destination,
  nonpositive queue or file size, negative backup count or out-of-range timeout.
- `RuntimeError`: a second valid setup while active, missing Loki dependency,
  or `get_logger()` outside an active configuration.
- File setup can fail on an inaccessible path. Correct the path or permissions before retrying.
  Failed setup restores process settings but does not delete created files or directories.
