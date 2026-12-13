# LoggingConfig

`LogLevel = int | str` (integers unchanged, string names resolved uppercase by logging).
Use `LogMode` StrEnum members `DEV="dev"`, `DEBUG="debug"`, `PROD="prod"`.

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
Supplying `redacted_keys` replaces the defaults. Use `noisy_loggers=()` to disable the default named logger overrides.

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
- `RuntimeError`: a second valid setup while active, missing `loki` extra,
  or `get_logger()` outside an active configuration.
- File setup can fail on an inaccessible path. Correct the path or permissions before retrying.
  Failed setup restores process settings but does not delete created files or directories.
