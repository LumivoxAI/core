[Contents](README.md) · [Русский](../ru/development.md)

# Developing Core

Install [uv](https://docs.astral.sh/uv/) and [just](https://just.systems/).
From the repository root, ensure `python3` on `PATH` is 3.13 or 3.14, then run
`just postclone` to sync every dependency group and extra. `just sync` selects
only the default environment. Run `just` to list recipes.

## Where changes belong

Under `src/lumivox_core/logger/`, `logger.py` defines the typed API and lazy
entrypoints. Keep its `__all__` aligned with `__init__.py`. Leave the package
root empty and preserve `py.typed`. `_logging.py` owns process state, processors,
formatters, delivery workers and sinks. Only `_LokiSink` loads the optional emitter.

Bound events merge context variables, add metadata and requested stack information,
redact fields and render exceptions in the producer before queueing. For standard
records each delivery copies producer context; formatting uses `record.created`
and captured stack text. Preserve this distinction when changing processors.

`_state_lock` serializes setup, acquisition and shutdown, not event calls. `ExitStack`
rolls back failed setup and transfers ownership to `_LoggingState` on success.
Detach handlers and restore settings before joining workers. Use queue shutdown,
not a sentinel requiring a free slot. Workers close their own sinks.

## Checks

| Task | Command |
| --- | --- |
| Focused class or method | `uv run pytest tests/test_logger.py::LoggingTests` (append `::test_name` for one method) |
| Default tests / all groups and extras | `just test` / `just test_all` (not a live Loki integration check) |
| Format / apply lint fixes | `just fmt` / `just lint_fix`; review the diff |
| After dependency changes in `pyproject.toml` | `just lock`; commit `uv.lock` |
| Before committing | `just precommit`: `fmt_check`, `lint`, `typecheck`, `test`, `lock_check` in order |
| Build wheel and source distribution | `just build` (`uv build --no-sources`); do not edit `dist/` |

Ruff targets Python 3.13, 120 columns, double quotes and length-sorted imports.
Strict mypy checks source and tests, including unreachable code.

Test critical outcomes and failure paths. Isolate global logging state, use temporary
directories and synthetic secrets, join producers and shut down before parsing JSON.
Keep unconditional teardown. Assert fields, not order, sleeps or exact timestamps.
Test terminal output separately from JSON and optional imports separately from network I/O.

When behavior changes, update affected examples, both documentation languages, the
English skill and [project contracts](../../AGENTS.md). Record the exact scope of
new evidence in the [conformance matrix](../../.agent/conformance-matrix.md).
