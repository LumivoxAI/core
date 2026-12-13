# lumivox-core

[Русская документация](doc/ru/README.md) · [English documentation](doc/en/README.md) · [Apache-2.0](LICENSE)

Reusable Python tools for Lumivox AI applications. The current component is
structured logging: send application events and standard Python logs to stdout,
rotating JSON files and optionally Grafana Loki. Requires Python 3.13 or 3.14.

## First event

```bash
uv add "lumivox-core @ git+https://github.com/LumivoxAI/core.git@master"
```

```python
from lumivox_core.logger import LoggingConfig, configure_logging, get_logger, shutdown_logging

configure_logging(LoggingConfig(application="orders"))
try:
    log = get_logger(request_id="req-42")
    log.info("order_created", order_id=17)
finally:
    shutdown_logging()
```

By default, stdout receives one JSON line per event at `INFO` or above.
Configure once at application startup: Core replaces the root logging handlers
until shutdown. Delivery is best effort; stop producers before shutting down.

## Documentation

- [Usage](doc/en/usage.md) — context, sensitive fields, destinations and delivery limits.
- [API reference](doc/en/api.md) — public types, defaults and errors.
- [Development](doc/en/development.md) — local setup, architecture and checks.
- [Agent skill](doc/llm/lumivox-core/SKILL.md) — task-specific instructions for coding agents.
