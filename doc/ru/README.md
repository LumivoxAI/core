# lumivox-core

[English](../en/README.md) · [Проект](../../README.md) · [Apache-2.0](../../LICENSE)

Набор инструментов для приложений Lumivox AI на Python 3.13 и 3.14. Сейчас доступно
структурированное логирование с аннотациями типов. Сам импорт пакета не открывает
файлы, не запускает потоки и не меняет настройки логирования.

## Быстрый старт

```bash
uv add "lumivox-core @ git+https://github.com/LumivoxAI/core.git@master"
```

Сохраните пример в `main.py` и запустите `uv run python main.py`:

```python
from lumivox_core.logger import LoggingConfig, configure_logging, get_logger, shutdown_logging

configure_logging(LoggingConfig(application="orders"))
try:
    log = get_logger(request_id="req-42")
    log.info("order_created", order_id=17)
finally:
    shutdown_logging()
```

В stdout появится одна строка JSON с полями `event="order_created"`, `order_id=17` и `request_id="req-42"`.

- [Использование](usage.md): интеграция библиотек, вывод событий, защита данных и диагностика потерь.
- [Справочник API](api.md): сигнатуры, значения по умолчанию, ограничения и ошибки.
- [Разработка](development.md): как вносить изменения в Core.
- [Скилл для агентов](../llm/lumivox-core/SKILL.md) на английском языке.
