---
name: lumivox-core
description: Integrate or troubleshoot lumivox-core structured logging in Python applications and libraries, or change the Core package itself. Not for generic Loki deployment or speech processing.
---

# Lumivox Core

## Connect a Python 3.13 or 3.14 project

Use the LumivoxAI/core Git dependency, not a package-index lookup. Merge this
entry into the consumer's `pyproject.toml` without replacing other dependencies:

```toml
[project]
dependencies = [
    "lumivox-core @ git+https://github.com/LumivoxAI/core.git@master",
]
```

For Loki, change only `lumivox-core` to `lumivox-core[loki]` before ` @ `.
Keep existing revision pins; `master` tracks a branch, not an immutable release.
Run `uv sync`, then `uv run python -c "from lumivox_core.logger import get_logger"`.

## Read only the relevant references

- [Application startup, library injection and event safety](references/events.md) — add logs, bind context, handle exceptions or mask fields.
- [Configuration and validation](references/config.md) — select constructor arguments, defaults or diagnose setup errors.
- [Routing and delivery](references/delivery.md) — choose output, diagnose missing records or tune queues and shutdown.
- [Core development](references/development.md) — change the package, not just a caller.

Use `lumivox_core.logger` exclusively for public imports. If the caller already
configures logging, reuse it. Never add process-wide setup to a library or import path.
