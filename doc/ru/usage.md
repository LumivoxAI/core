[Оглавление](README.md) · [English](../en/usage.md)

# Использование структурированного логирования

## Приложение и библиотеки

Настройте логирование один раз при старте приложения до запуска рабочих потоков.
Core заменяет обработчики корневого логгера Python и настраивает `structlog`.
Если логирование настраивает фреймворк, согласуйте с ним порядок инициализации.
Передавайте в библиотеки готовый `Logger`: они добавляют контекст, но не управляют
настройкой и остановкой логирования.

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

В файл попадут все три записи. В консоли не будет `input_received`: её порог — `INFO`.
У двух событий парсера будут поля `component` и `job_id`. Стандартный логгер выведет
`processed 1 jobs` без отдельного поля с числом заданий.

## События и секреты

Обычная JSON-запись от `Logger` содержит `event`, `application`, `logger`, `level`,
`timestamp` (ISO, UTC), поля контекста и аргументы события. При ошибке может добавиться
`exception` с трассировкой. Записи стандартного `logging`, дошедшие до корневого
логгера, сохраняют контекст и время создания, но могут не содержать `application`.

Значения по совпавшим ключам заменяются на `[REDACTED]`, в том числе в словарях
внутри списков и кортежей. Сравнение игнорирует регистр и заменяет дефисы на
подчёркивания, сохраняя исходное имя поля. `X-API-Key` совпадёт с `x_api_key`,
но `access_token` не совпадёт с `token`. Параметр `redacted_keys` заменяет весь
набор ключей. Чтобы расширить его, перед настройкой выполните:

```python
from dataclasses import replace

config = replace(config, redacted_keys=config.redacted_keys | {"access_token"})
```

Не помещайте секреты в текст события, форматированные сообщения, URL, исключения,
строковые представления объектов и метки Loki. Проверка ключей не очищает произвольный текст.

## Куда отправлять события

- **stdout**: `LogMode.DEV` использует Rich, `DEBUG` выводит JSON с отступами,
  `PROD` — по одной строке на событие. Режим не меняет порог: для отладочных
  сообщений нужен `level="DEBUG"`.
- **Файл**: родительские каталоги создаются автоматически. Размер задаётся в байтах.
  `backup_count=0` отключает ротацию, а не запись. Кодировка — UTF-8.
- **Loki**: установите `uv add "lumivox-core[loki] @ git+https://github.com/LumivoxAI/core.git@master"`.
  Укажите в переменной окружения
  приложения `LOKI_PUSH_URL` адрес приёма событий (обычно заканчивается на `/loki/api/v1/push`).
  Чтобы оставить stdout и отправлять в Loki события от `WARNING`, замените конфигурацию выше:

```python
import os

from lumivox_core.logger import LoggingConfig, LokiConfig

config = LoggingConfig(
    application="worker",
    loki=LokiConfig(url=os.environ["LOKI_PUSH_URL"], labels={"region": "eu"}, level="WARNING"),
)
```

Loki использует версию `1` и метки `application` и `environment` (значение режима).
Пользовательские метки имеют приоритет. Файл и Loki всегда получают однострочный JSON.
Символы вне ASCII сохраняются, неподдерживаемые значения преобразуются через `str`.

## Если события пропадают

1. Проверьте уровни именованных логгеров и передачу записей корневому логгеру.
   Для [noisy_loggers](api.md) Core задаёт `WARNING`. Корневой порог — минимум
   общего уровня и явно заданных уровней получателей, даже без stdout. У очереди
   минимальный порог её получателей, затем каждый получатель фильтрует записи отдельно.
2. При остановке проверьте в stderr счётчики потерь в очередях и необработанных ошибок
   получателей. Консоль и файл делят очередь, у Loki своя. Каждая вмещает `queue_size`
   записей. При заполнении новая запись теряется для этой группы. Только локальная
   очередь допускает ожидание: `local_queue_timeout=0.05` даёт до 50 мс на каждую запись.
   Loki не ждёт места. Тайм-аут HTTP в три секунды относится к подключению и чтению,
   а не ко всему запросу.
3. Остановите источники событий и дождитесь их завершения. Вызовите `shutdown_logging()`,
   хотя обработчик выхода установлен автоматически. Восстанавливаются прежние обработчики,
   уровни, класс логгера и настройки `structlog`. На каждый поток доставки отводится до
   пяти секунд, затем остаток очереди отбрасывается. Начатый ввод-вывод может завершиться
   позже. Гарантии доставки нет: для аудита без потерь нужен другой механизм.
