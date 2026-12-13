# lumivox-core

[Русский](../ru/README.md) · [Project](../../README.md) · [Apache-2.0](../../LICENSE)

Typed structured logging for Python 3.13 and 3.14. Importing the package does not
open files, start workers or change logging settings.

## Quick start

```bash
uv add "lumivox-core @ git+https://github.com/LumivoxAI/core.git@master"
```

Save as `main.py` and run `uv run python main.py`:

```python
from lumivox_core.logger import LoggingConfig, configure_logging, get_logger, shutdown_logging

configure_logging(LoggingConfig(application="orders"))
try:
    log = get_logger(request_id="req-42")
    log.info("order_created", order_id=17)
finally:
    shutdown_logging()
```

Expect one JSON line on stdout with `event="order_created"`, `order_id=17` and `request_id="req-42"`.

- [Usage](usage.md): integrate libraries, route events, protect fields and diagnose losses.
- [API](api.md): signatures, defaults, validation and lifecycle errors.
- [Development](development.md): work on Core itself.
- [Agent skill](../llm/lumivox-core/SKILL.md): choose a task-specific reference.
