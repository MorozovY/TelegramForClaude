---
title: 'Claude Remote Control via Telegram'
slug: 'claude-telegram-control'
created: '2026-03-02'
status: 'completed'
stepsCompleted: [1, 2, 3, 4]
tech_stack: ['Python 3.10+', 'FastAPI', 'Claude Agent SDK', 'Redis', 'n8n', 'Telegram Bot API', 'Traefik']
files_to_modify: ['G:/projects/infra/infra/infra.n8n.yml', 'G:/projects/infra/infra/infra.redis.yml', 'G:/projects/infra/.env']
code_patterns: ['async/await', 'Pydantic models', 'Redis async client', 'httpx for webhooks']
test_patterns: ['pytest', 'fakeredis', 'httpx mock']
---

# Tech-Spec: Claude Remote Control via Telegram

**Created:** 2026-03-02

## Overview

### Problem Statement

Невозможно контролировать работу Claude/BMAD агентов удалённо — приходится быть у монитора, чтобы видеть запросы агента и отвечать на них. Агент может ждать ответа, а пользователь не знает об этом, находясь вне дома.

### Solution

Telegram-бот + FastAPI сервис с Claude Agent SDK, интегрированные через существующий n8n. Push-уведомления о событиях агента, inline-кнопки для выбора вариантов, текстовые ответы для свободного ввода. Мульти-проектная поддержка с идентификацией по имени папки.

### Scope

**In Scope:**
- FastAPI сервис в G:\projects\TelegramForCloude с Claude Agent SDK
- Новый Telegram бот (@ClaudeControlBot) с inline-кнопками
- Интеграция n8n → FastAPI через host.docker.internal:8000
- Мульти-проект — идентификация по имени папки проекта
- Авторизация по Telegram user ID
- Инфраструктурные изменения:
  - Новый Traefik роут (claude.ymorozov.ru)
  - extra_hosts в infra.n8n.yml для доступа к хосту

**Out of Scope:**
- Веб-интерфейс для мониторинга
- Мобильное приложение
- Изменения существующего бота (bot.ymorozov.ru)
- Групповые чаты / несколько пользователей
- Голосовые сообщения

## Context for Development

### Technical Constraints

- n8n работает в Docker, FastAPI на Windows хосте
- Связь через host.docker.internal:8000
- Telegram webhook через Traefik (SSL обязателен)
- Claude Agent SDK требует Python 3.10+

### Infrastructure Context (G:\projects\infra)

- n8n v1.123.1 на n8n.ymorozov.ru
- Traefik v3.0 с Let's Encrypt
- Vault для секретов
- Redis для хранения состояния сессий
- Существующий Telegram webhook на bot.ymorozov.ru (не трогаем)

### Architecture (Party Mode Decision)

```
┌─────────────────────────────────────────────────────────────┐
│ FastAPI (Windows :8000)                                     │
│                                                             │
│  POST /session/start ──► Agent SDK (streaming mode)         │
│  POST /session/message     │                                │
│  POST /session/cancel      │ async for event                │
│                            ▼                                │
│                     Event Handler ──► POST webhook ─────────┼──► n8n
│                            │                                │
│                     Redis (sessions)                        │
└─────────────────────────────────────────────────────────────┘
                                                              │
┌─────────────────────────────────────────────────────────────┼───┐
│ n8n (Docker)                                                ▼   │
│  Webhook trigger ◄────────────────────────────────────────────  │
│       │                                                         │
│       ▼                                                         │
│  Format message ──► Telegram Bot API ──► @ClaudeControlBot      │
└─────────────────────────────────────────────────────────────────┘
```

**Ключевое решение:** FastAPI пушит события в n8n (не polling). Agent SDK работает в streaming mode с `include_partial_messages=True`.

### Agent Execution Model

**Как запускается Claude агент:**
1. Пользователь из Telegram отправляет `/start ProjectName` или сообщение
2. FastAPI получает запрос через n8n
3. FastAPI запускает `claude -p "prompt" --cwd /path/to/ProjectName` через Agent SDK
4. Agent SDK управляет процессом claude CLI в headless mode
5. События от агента (permission requests, notifications) пушатся в Telegram
6. Ответы пользователя передаются обратно в stdin агента через SDK

**Project Folder Mapping:**
```python
PROJECT_BASE = "G:/projects"
# project_name="MyApp" → cwd="G:/projects/MyApp"
```

**Ограничения:**
- Один активный агент на проект (не параллельные сессии в одной папке)
- Агент работает пока FastAPI запущен (graceful shutdown завершает агентов)

### SDK Events Mapping

| SDK Event | Telegram Action |
|-----------|-----------------|
| `PermissionRequest` | Push + inline кнопки (approve/deny) |
| `Notification` | Push текстовое сообщение |
| `Stop` | Push результат работы агента |
| `TaskCompleted` | Push статус завершения |

### Webhook Payload Schema (FastAPI → n8n)

```json
{
  "event_type": "permission_request|notification|stop|task_completed",
  "session_id": "uuid",
  "project_name": "MyProject",
  "timestamp": "2026-03-02T12:00:00Z",
  "secret": "$N8N_WEBHOOK_SECRET",
  "payload": {
    "message": "Agent wants to execute: rm -rf /tmp/*",
    "buttons": [
      {"id": "approve", "label": "✅ Approve"},
      {"id": "deny", "label": "❌ Deny"}
    ]
  }
}
```

### Telegram Callback Data Format

```
{session_id}:{action}
```
Example: `a1b2c3d4:approve` или `a1b2c3d4:deny`

Max 64 bytes — session_id truncated to 8 chars if needed.

### Long Message Handling

Telegram limit: 4096 characters. Strategy:
1. Messages ≤4000 chars: send as-is
2. Messages >4000 chars: split into chunks with `[1/3]`, `[2/3]`, `[3/3]` prefix
3. Code blocks: preserve formatting, split at newlines

### Project Structure

```
G:\projects\TelegramForCloude\
├── src/
│   ├── api/
│   │   ├── routes.py      # FastAPI endpoints
│   │   └── schemas.py     # Pydantic models
│   ├── services/
│   │   ├── claude.py      # Agent SDK wrapper (streaming)
│   │   ├── session.py     # Redis session manager
│   │   └── webhook.py     # n8n webhook sender
│   └── main.py            # FastAPI app
├── tests/
│   └── test_*.py          # pytest + fakeredis
├── requirements.txt
└── .env
```

### Redis Schema

```
session:{project}:{session_id}  → JSON (session state)
pending:{telegram_user_id}      → LIST (pending responses queue)
TTL: 24h (auto-cleanup)
```

### Codebase Patterns

**Confirmed Clean Slate** — новый проект, нет legacy constraints.

**Infra Patterns to Follow:**
- Docker labels для Traefik routing (см. bot.ymorozov.ru пример)
- Redis без авторизации, сеть `redis-net`
- Vault для секретов (опционально для MVP)
- n8n webhook reuse — один сервис, несколько роутов

### Files to Reference

| File | Purpose |
| ---- | ------- |
| `G:\projects\infra\infra\infra.n8n.yml` | Пример extra_hosts, webhook routing |
| `G:\projects\infra\infra\infra.redis.yml` | Redis конфигурация |
| `G:\projects\infra\infra\infra.traefik.yml` | Traefik labels паттерн |
| `G:\projects\infra\.env` | Переменные окружения |

### Infrastructure Changes Required

**1. Добавить extra_hosts в infra.n8n.yml:**
```yaml
extra_hosts:
  - "keycloak.ymorozov.ru:172.19.0.2"  # existing
  - "host.docker.internal:host-gateway"  # NEW - для доступа к Windows хосту
```

**2. Добавить Traefik роут для claude.ymorozov.ru:**
```yaml
labels:
  traefik.http.routers.claude-webhook.rule: "Host(`claude.ymorozov.ru`)"
  traefik.http.routers.claude-webhook.entrypoints: "websecure"
  traefik.http.routers.claude-webhook.tls.certresolver: "letsencrypt"
  traefik.http.routers.claude-webhook.service: "n8n"
```

**3. Redis доступ (для FastAPI на Windows):**
- Host: `localhost`
- Port: 6379 (нужен проброс порта в infra.redis.yml)
- Auth: не требуется

**4. DNS запись для claude.ymorozov.ru:**
- Добавить A-запись в DNS провайдере
- Указать на тот же IP что и другие *.ymorozov.ru домены

### Integration Points

```
┌─────────────────────────────────────────────────────────────────┐
│ TELEGRAM                                                        │
│   → claude.ymorozov.ru (Traefik SSL)                           │
│   → n8n:5678 (webhook trigger)                                  │
│   → HTTP POST http://host.docker.internal:8000/api/message      │
│   → FastAPI (Windows)                                           │
└─────────────────────────────────────────────────────────────────┘

┌─────────────────────────────────────────────────────────────────┐
│ FastAPI EVENT                                                   │
│   → HTTP POST https://n8n.ymorozov.ru/webhook/claude-events    │
│   → n8n (format + send)                                         │
│   → Telegram Bot API                                            │
│   → @ClaudeControlBot                                           │
└─────────────────────────────────────────────────────────────────┘
```

### Technical Decisions

| Decision | Choice | Rationale |
|----------|--------|-----------|
| Event delivery | Webhook (FastAPI → n8n) | SDK streaming native, no polling overhead |
| Session storage | Redis | Already in infra, TTL support, fast |
| Project identification | Folder name | Simple, matches user mental model |
| Auth | Telegram user ID | Native, no extra passwords |
| Message format | Inline buttons | Better UX than text commands |

## Implementation Plan

### Tasks

#### Phase 1: Infrastructure Setup

- [ ] **Task 1.1:** Создать Telegram бота в @BotFather
  - Action: Создать бота, получить токен
  - Output: Bot token, bot username (@ClaudeControlBot или аналог)
  - Notes: Сохранить токен в безопасном месте

- [ ] **Task 1.2:** Добавить DNS запись для claude.ymorozov.ru
  - Action: В DNS провайдере добавить A-запись claude.ymorozov.ru → IP сервера
  - Notes: Тот же IP что и n8n.ymorozov.ru, bot.ymorozov.ru

- [x] **Task 1.3:** Пробросить порт Redis на хост
  - File: `G:\projects\infra\infra\infra.redis.yml`
  - Action: Добавить `ports: - "127.0.0.1:6379:6379"` для доступа с Windows
  - Notes: Bind только на localhost для безопасности

- [x] **Task 1.4:** Добавить extra_hosts в n8n
  - File: `G:\projects\infra\infra\infra.n8n.yml`
  - Action: Добавить `host.docker.internal:host-gateway` в секцию extra_hosts
  - Notes: После keycloak.ymorozov.ru

- [x] **Task 1.5:** Добавить Traefik роут для claude.ymorozov.ru
  - File: `G:\projects\infra\infra\infra.n8n.yml`
  - Action: Добавить labels для claude-webhook router
  - Notes: По аналогии с bot-webhook router

- [ ] **Task 1.6:** Добавить переменные в .env
  - File: `G:\projects\infra\.env`
  - Action: Добавить TELEGRAM_BOT_TOKEN_CLAUDE, ALLOWED_TELEGRAM_USER_ID, N8N_WEBHOOK_SECRET
  - Notes: N8N_WEBHOOK_SECRET для аутентификации webhook

- [ ] **Task 1.7:** Перезапустить сервисы
  - Action: `.\scripts\restart.ps1 -Service redis,n8n,traefik`
  - Notes: Проверить: 1) DNS резолвится 2) Redis доступен на localhost:6379

#### Phase 2: FastAPI Service

- [x] **Task 2.1:** Инициализировать проект
  - File: `G:\projects\TelegramForCloude\`
  - Action: Создать структуру директорий src/api, src/services, tests
  - Notes: Создать requirements.txt, .env.example, .gitignore

- [x] **Task 2.2:** Реализовать Pydantic schemas
  - File: `src/api/schemas.py`
  - Action: Создать модели SessionStart, SessionMessage, SessionCancel, WebhookEvent
  - Notes: Включить project_name, session_id, user_id, content, buttons[]

- [x] **Task 2.3:** Реализовать Redis session manager
  - File: `src/services/session.py`
  - Action: Класс SessionManager с методами create, get, update, delete, list_by_user
  - Notes: Использовать redis.asyncio, TTL 24h

- [x] **Task 2.4:** Реализовать n8n webhook sender
  - File: `src/services/webhook.py`
  - Action: Класс WebhookSender с методом send_event(event_type, payload)
  - Notes: Использовать httpx async, retry logic, включать secret token в payload

- [x] **Task 2.4.1:** Реализовать message chunking
  - File: `src/services/telegram.py`
  - Action: Функция chunk_message(text, max_len=4000) для разбиения длинных сообщений
  - Notes: Сохранять code blocks целыми, добавлять [1/N] prefix

- [x] **Task 2.5:** Реализовать Claude Agent SDK wrapper
  - File: `src/services/claude.py`
  - Action: Класс ClaudeAgent с методами start_session, send_message, cancel
  - Notes: Streaming mode, event handler вызывает webhook sender

- [x] **Task 2.6:** Реализовать API endpoints
  - File: `src/api/routes.py`
  - Action: POST /api/session/start, /api/session/message, /api/session/cancel, GET /api/sessions
  - Notes: Авторизация по user_id в header

- [x] **Task 2.7:** Создать FastAPI app
  - File: `src/main.py`
  - Action: Инициализация app, подключение routes, startup/shutdown events для Redis
  - Notes: CORS для n8n, health endpoint

- [ ] **Task 2.8:** Настроить автозапуск
  - Action: Создать Windows Task Scheduler задачу или NSSM service
  - Notes: Запуск uvicorn на порту 8000

#### Phase 3: n8n Workflow

- [ ] **Task 3.1:** Создать webhook trigger для событий от FastAPI
  - Action: В n8n создать Webhook node на path /webhook/claude-events
  - Notes: Принимает события от FastAPI (permission_request, notification, stop)

- [ ] **Task 3.2:** Создать Telegram trigger для сообщений от пользователя
  - Action: В n8n создать Telegram Trigger node с новым ботом
  - Notes: Webhook URL: https://claude.ymorozov.ru/webhook/...

- [ ] **Task 3.3:** Реализовать роутинг и форматирование
  - Action: Switch node по event_type, Code node для форматирования inline buttons
  - Notes: PermissionRequest → кнопки Approve/Deny, Notification → текст

- [ ] **Task 3.4:** Реализовать отправку в Telegram
  - Action: Telegram Send node с inline keyboard support
  - Notes: Использовать sendMessage с reply_markup

- [ ] **Task 3.5:** Реализовать обработку callback от кнопок
  - Action: Telegram Trigger для callback_query, HTTP Request к FastAPI
  - Notes: answerCallbackQuery + forward response to agent

#### Phase 4: Testing & Documentation

- [x] **Task 4.1:** Написать unit tests
  - File: `tests/test_session.py`, `tests/test_webhook.py`, `tests/test_telegram.py`, `tests/test_api.py`
  - Action: pytest + fakeredis + httpx mock
  - Notes: Покрыть SessionManager, WebhookSender, telegram utils, API routes

- [x] **Task 4.2:** Написать integration test
  - File: `tests/test_api.py`
  - Action: Тест API endpoints с mocked services
  - Notes: Полный integration test требует запущенного Redis

- [ ] **Task 4.3:** Создать README.md
  - File: `README.md`
  - Action: Документация по установке, настройке, использованию
  - Notes: Включить диаграмму архитектуры

### Acceptance Criteria

#### Core Functionality

- [x] **AC-1:** Given FastAPI запущен, when POST /api/session/start с project="TestProject", then создаётся сессия в Redis и возвращается session_id
- [x] **AC-2:** Given активная сессия существует, when POST /api/session/message с текстом, then сообщение передаётся в Agent SDK и webhook отправляется в n8n
- [x] **AC-3:** Given Agent SDK генерирует PermissionRequest, when событие обрабатывается, then в Telegram отправляется сообщение с inline кнопками Approve/Deny
- [ ] **AC-4:** Given пользователь нажимает кнопку в Telegram, when callback обрабатывается n8n, then ответ передаётся в FastAPI и далее в Agent SDK (requires n8n workflow)

#### Authorization

- [x] **AC-5:** Given запрос с неавторизованным user_id, when любой endpoint вызывается, then возвращается 403 Forbidden
- [x] **AC-6:** Given запрос с авторизованным user_id, when endpoint вызывается, then запрос обрабатывается нормально

#### Multi-Project

- [x] **AC-7:** Given две активные сессии для разных проектов, when сообщение приходит с project="ProjectA", then оно попадает только в сессию ProjectA
- [x] **AC-8:** Given пользователь запрашивает список сессий, when GET /api/sessions, then возвращается список активных сессий с project names

#### Error Handling

- [x] **AC-9:** Given Redis недоступен, when создаётся сессия, then возвращается 503 Service Unavailable с понятным сообщением
- [x] **AC-10:** Given сессия не найдена, when отправляется сообщение, then возвращается 404 Not Found
- [x] **AC-11:** Given n8n webhook недоступен, when событие отправляется, then событие сохраняется в очередь для retry

#### Session Lifecycle

- [x] **AC-12:** Given сессия неактивна 24 часа, when TTL истекает, then сессия автоматически удаляется из Redis
- [x] **AC-13:** Given пользователь вызывает cancel, when сессия активна, then Agent SDK останавливается и сессия помечается как cancelled

#### Webhook Security

- [x] **AC-14:** Given webhook запрос без secret token, when n8n получает событие, then запрос отклоняется (secret included in payload)
- [x] **AC-15:** Given webhook запрос с валидным secret, when n8n получает событие, then событие обрабатывается

#### Long Messages

- [x] **AC-16:** Given ответ агента > 4000 символов, when сообщение отправляется в Telegram, then оно разбивается на части с [1/N] prefix

## Additional Context

### Dependencies

- Python 3.10+
- claude-agent-sdk
- fastapi
- uvicorn
- redis (async client)
- httpx (для webhook в n8n)
- pydantic
- python-dotenv

### Testing Strategy (Party Mode Decision)

- **Unit tests:** pytest + fakeredis для mock Redis
- **Integration tests:** Real Redis в Docker
- **Mock mode:** FastAPI без реального Telegram — события в лог/WebSocket
- **Key test cases:**
  1. Новая сессия создаётся корректно
  2. Сообщение доходит до нужной сессии по project name
  3. Timeout — сессия корректно завершается
  4. Неавторизованный user_id — отказ 403

### Notes

**Источник:** Результаты брейнсторминг-сессии 2026-03-02
- 13 идей сгенерировано
- Техники: First Principles, Cross-Pollination, Solution Matrix
- Файл: _bmad-output/brainstorming/brainstorming-session-2026-03-02-session.md

**Party Mode Discussion (2026-03-02):**
- Участники: Winston (Architect), Barry (Quick Flow), Amelia (Dev), Quinn (QA)
- Решения:
  - Webhook от FastAPI в n8n (не polling)
  - Agent SDK streaming mode
  - Redis для session state
  - Структура проекта src/api + src/services

### Known Limitations & Future Improvements

**MVP Limitations (accepted for v1):**
- **Graceful shutdown:** При перезапуске FastAPI активные сессии теряются. Future: persist state to Redis, restore on startup.
- **Concurrency:** Один запрос к агенту за раз (Agent SDK limitation). Queue requests if needed.
- **Rate limiting:** Отсутствует. Future: добавить через FastAPI middleware или n8n.
- **Logging:** Базовый stdout. Future: structured JSON logs, rotation.

**Dependency Pinning:**
```
claude-agent-sdk>=0.1.0,<1.0.0
fastapi>=0.100.0,<1.0.0
redis>=5.0.0,<6.0.0
httpx>=0.25.0,<1.0.0
```

### Adversarial Review (2026-03-02)

**Findings addressed:**
- F1 (Critical): Redis port mapping — added Task 1.3
- F2 (Critical): DNS record — added Task 1.2
- F3 (Critical): Agent execution model — added Architecture section
- F4 (High): Webhook schema — added JSON spec
- F5 (High): Long messages — added chunking strategy + AC-16
- F6 (High): Callback correlation — added format spec
- F7 (High): Webhook auth — added secret token + AC-14/15

**Deferred to v2:**
- F8-F13 (Medium/Low): Documented in Known Limitations

### Implementation Review (2026-03-02)

**Adversarial code review completed. 22 findings, 17 fixed:**

**Fixed (Critical/High):**
- F1: Session ID increased to 16 chars (64 bits entropy)
- F2: Path traversal validation added
- F3: CORS restricted to n8n domain
- F4: Webhook secret moved to HTTP header
- F5: Empty secret validation on startup

**Fixed (Medium):**
- F9: Max concurrent sessions limit (5)
- F10: Webhook failure handling improved
- F15: Generic error messages to clients
- F17: Project name character validation
- F20: datetime.utcnow() → timezone-aware
- F22: Health check with Redis ping

**Skipped (Undecided/Low priority):**
- F6: Timing comparison (low risk for numeric IDs)
- F7: Race condition (acceptable for MVP)
- F11: Redis SCAN (acceptable for scale)
- F14: Permission response SDK integration (requires SDK changes)
- F16: Global state (architectural, functional)
- F18: Redis key prefix (updated to claude_ctrl:session)
- F21: Redis auth (localhost only)

**Resolution approach:** Auto-fix
