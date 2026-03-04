# Claude Telegram Control

Система удалённого управления Claude/BMAD агентами через Telegram. Позволяет взаимодействовать с Claude Code SDK посредством сообщений в Telegram, используя n8n как промежуточный слой для обработки webhook-событий.

## Архитектура

```
Telegram -> n8n -> FastAPI -> Claude Code SDK
                     |
                   Redis (сессии)
```

- **FastAPI** — HTTP API для приёма команд и отправки событий
- **Redis** — хранение состояния сессий агентов
- **n8n** — обработка webhook-событий и интеграция с Telegram Bot API
- **Claude Code SDK** — взаимодействие с Claude агентами

## Требования

- Python 3.10+
- Redis
- n8n (для интеграции с Telegram)

## Установка

1. Клонируйте репозиторий:
```bash
git clone <repo-url>
cd claude-telegram-control
```

2. Создайте виртуальное окружение и установите зависимости:
```bash
python -m venv venv
source venv/bin/activate  # Linux/macOS
venv\Scripts\activate     # Windows

pip install -e .
```

3. Для разработки установите дополнительные зависимости:
```bash
pip install -e ".[dev]"
```

4. Скопируйте и настройте переменные окружения:
```bash
cp .env.example .env
```

Отредактируйте `.env`:
- `REDIS_HOST`, `REDIS_PORT` — параметры подключения к Redis
- `N8N_WEBHOOK_URL` — URL вашего n8n webhook
- `N8N_WEBHOOK_SECRET` — секретный ключ для аутентификации webhook
- `ALLOWED_TELEGRAM_USER_ID` — ID пользователя Telegram, которому разрешено управление
- `PROJECT_BASE` — базовый путь к проектам для Claude Agent

## Запуск

```bash
python -m src.main
```

Или через uvicorn:
```bash
uvicorn src.main:app --host 0.0.0.0 --port 8000
```

## Структура проекта

```
src/
├── main.py           # Точка входа FastAPI приложения
├── config.py         # Конфигурация (Pydantic Settings)
├── api/
│   ├── routes.py     # HTTP эндпоинты
│   └── schemas.py    # Pydantic модели запросов/ответов
└── services/
    ├── claude.py     # Интеграция с Claude Code SDK
    ├── session.py    # Управление сессиями (Redis)
    ├── telegram.py   # Утилиты для Telegram
    └── webhook.py    # Отправка событий в n8n
```

## Тестирование

```bash
pytest
```

## n8n Workflow

Файл `n8n-workflow.json` содержит workflow для n8n. Секреты хранятся в HashiCorp Vault.

### Настройка Vault

Добавьте секреты в Vault:
```bash
vault kv put secret/claude-telegram \
  webhook_secret="<your-webhook-secret>" \
  chat_id="<your-telegram-chat-id>" \
  bot_token="<your-telegram-bot-token>"
```

### Настройка n8n

1. Создайте Telegram Credentials в n8n с именем "Claude Bot"
2. Импортируйте `n8n-workflow.json`
3. Перезапустите n8n для загрузки секретов из Vault

Workflow использует переменные окружения:
- `$env.CLAUDE_WEBHOOK_SECRET` — секрет для аутентификации webhook
- `$env.CLAUDE_CHAT_ID` — ID чата Telegram для уведомлений

## Лицензия

MIT
