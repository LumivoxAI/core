[Оглавление](README.md) · [English](../en/api.md)

# Справочник Python API

Все девять публичных имён импортируются из `lumivox_core.logger`, а не из `lumivox_core`.

- `configure_logging(config: LoggingConfig) -> None` запускает логирование для всего процесса.
- `get_logger(**initial_context: Any) -> Logger` доступен после настройки. Здесь значение
  `application` из конфигурации приоритетнее переданного аргумента, но последующий
  вызов `bind` или поле события может его переопределить.
- `shutdown_logging() -> None` останавливает доставку. Повторный вызов безопасен.
  После перезапуска получите новые логгеры.
- `Logger` — протокол. `bind(**new_values: Any) -> Self` возвращает новый логгер.
  У методов `debug`, `info`, `warning`, `error`, `critical`, `exception` одна сигнатура:
  `(event: str, **kwargs: Any) -> None`. Вызывайте `exception` в блоке `except`.
- `LogLevel = int | str`: числа передаются без изменений, строки приводятся к верхнему
  регистру и разрешаются по именам уровней стандартного модуля `logging`.
- `LogMode` — `StrEnum`: `DEV = "dev"`, `DEBUG = "debug"`, `PROD = "prod"`. Передавайте элементы перечисления.

## LoggingConfig

Все три класса конфигурации — `dataclass` с `frozen=True` и `slots=True`.
Вложенные словари остаются изменяемыми. Поля перечислены в порядке аргументов
конструктора. Необязательные аргументы удобнее передавать по имени.

| Поле | Тип | По умолчанию |
| --- | --- | --- |
| `application` | `str` | обязательная непустая строка |
| `mode` | `LogMode` | `LogMode.PROD` |
| `level` | `LogLevel` | `logging.INFO` |
| `console` | `bool` | `True` |
| `file` | `RotatingFileConfig` или `None` | `None` |
| `loki` | `LokiConfig` или `None` | `None` |
| `queue_size` | `int` | `10_000` |
| `noisy_loggers` | `tuple[str, ...]` | `hpack`, `httpx`, `httpcore`, `openai`, `urllib3`, `watchfiles` |
| `redacted_keys` | `frozenset[str]` | `api_key`, `authorization`, `cookie`, `password`, `secret`, `set_cookie`, `token`, `x_api_key` |
| `local_queue_timeout` | `float` | `0.0` |

`local_queue_timeout` задаётся в секундах от нуля до `threading.TIMEOUT_MAX` включительно.
Чтобы не менять уровни именованных логгеров, передайте `noisy_loggers=()`.

## Конструкторы получателей

```text
RotatingFileConfig(path: str | Path, max_bytes: int = 50 * 1024 * 1024,
                   backup_count: int = 5, level: LogLevel | None = None)
LokiConfig(url: str, labels: Mapping[str, str] = ..., level: LogLevel | None = None)
```

По умолчанию `labels` — новый пустой словарь. При `level=None` получатель наследует общий уровень.

## Ошибки настройки

Проверки выполняются при настройке логирования, а не при создании объектов конфигурации.

- `ValueError`: пустое имя приложения, неверный режим или имя уровня, отключены все
  получатели, размер очереди или лимит файла не положителен, число копий отрицательно
  или время ожидания вне допустимого диапазона.
- `RuntimeError`: повторная корректная настройка без остановки, отсутствующая зависимость
  для Loki или вызов `get_logger()` вне периода работы логирования.
- Если не удалось открыть файл, проверьте путь и права перед повторной попыткой.
  При сбое настройки параметры процесса восстанавливаются, но созданные файлы и каталоги остаются.
