# News Agent Service

Небольшой FastAPI-сервис для группировки новостей по событиям через OpenCode CLI.

## Установка

```bash
pip install -r requirements.txt
```

## Проверка OpenCode

Убедитесь, что CLI установлен и доступен в `PATH`:

```bash
opencode --version
```

## Запуск

```bash
uvicorn app.api.main:app --host 0.0.0.0 --port 8000
```

## Проверка health endpoint

```bash
curl http://localhost:8000/health
```

Ответ:

```json
{
  "status": "healthy",
  "services": {
    "postgres": "ok",
    "redis": "ok",
    "qdrant": "ok"
  }
}
```

## Тестовый запрос

```bash
curl -X POST http://localhost:8000/summarize-news \
  -H "Content-Type: application/json" \
  -H "X-API-Key: $API_KEY" \
  -H "Authorization: Bearer $ACCESS_TOKEN" \
  -d @examples/request.json
```

Access token получается через `POST /auth/login`. Полное описание авторизации и запуска находится в основном [README.md](README.md).

## Пример входного JSON

```json
{
  "articles": [
    {
      "title": "OpenAI releases a new model for developers",
      "url": "https://example.com/openai-new-model-1",
      "source": "Tech Daily",
      "published_at": "2026-07-10T09:00:00Z",
      "language": "en",
      "description": "OpenAI introduced a new model aimed at software developers and enterprise users."
    }
  ],
  "target_language": "ru",
  "top_k": 10
}
```

Обязательные поля статьи: `title` и `url`.

Если у статьи есть `text`, сервис передает его как основной текст для суммаризации. Если `text` нет, используется `description`. Если нет ни `text`, ни `description`, используется только `title`.

Сервис также принимает типовые ответы NewsAPI (`articles`), TheNewsAPI (`data`), Tavily (`results`) и Google/Bing Search (`organic_results`). Такие записи нормализуются к внутреннему формату статьи перед запуском OpenCode.

Инструкция для OpenCode вынесена в проектный skill:

```text
.opencode/skills/news-event-summary/SKILL.md
```

## Пример ответа

```text
Топ событий:

1. OpenAI выпустила новую модель

Кратко:
OpenAI представила новую модель для разработчиков и корпоративных пользователей. Несколько источников указывают, что модель доступна через API.

Почему это важно:
Это может быть важно для команд, которые используют модели OpenAI в продуктах и рабочих процессах.

Источники:
- Tech Daily: https://example.com/openai-new-model-1
- AI Wire: https://example.com/openai-new-model-2
```

## Ошибки

Успешный ответ возвращается как `text/plain`.

Ошибки возвращаются как JSON:

- `400` — список `articles` пустой.
- `502` — OpenCode завершился с ошибкой, CLI не найден или модель вернула ответ неверного формата.
- `504` — OpenCode не успел завершиться за 180 секунд.
