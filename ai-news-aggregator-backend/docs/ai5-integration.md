# Интеграция `feature/AI-5-mergefix`

Этот документ объясняет, как работа из `feature/AI-5-mergefix` встроена в
`feature/faster-collection`, какие решения сохранены и где продолжать разработку.

## Что перенесено из AI-5

- полноценные JWT access/refresh-сессии и отзыв всех сессий;
- `story_linker` для объединения продолжений одного события между разными запусками;
- асинхронный запуск discovery-поиска со статусом задачи;
- опциональный `AsyncIOScheduler`;
- Miniflux как дополнительный источник;
- Vue 3 интерфейс в `app/frontend`;
- тесты авторизации и сквозного связывания сюжетов.

## Что улучшено при интеграции

Изменения AI-5 не заменялись целиком другой реализацией. К ним подключены уже
проверенные части основной ветки:

- один совместимый контракт регистрации и входа для существующего и нового UI;
- миграция сохраняет прежние аккаунты, пароли и refresh-сессии;
- ручной сбор выполняется Celery worker и отдаёт фазы, процент и текст ошибки;
- embeddings считаются одной пачкой, а AI-summary параллельно только для крупных
  многосоставных сюжетов;
- статья появляется в ленте до окончания тяжёлого AI-обогащения;
- лента по умолчанию сортируется прежде всего по дате, важность используется как
  дополнительный сигнал; доступен отдельный режим `sort=important`;
- `story_linker` ищет продолжение только среди недавних сюжетов той же темы;
- scheduler сохранён, но по умолчанию выключен (`ENABLE_SCHEDULER=false`);
- Miniflux использует отдельную БД и секреты из `.env`, а не пароль в Git;
- внутренние порты PostgreSQL, Redis, Qdrant и Miniflux по умолчанию привязаны к
  `127.0.0.1`;
- Vue-приложение переведено с demo-login на реальные `/auth`, `/topics`, `/news`.

## Карта кода

| Область | Основные файлы |
|---|---|
| HTTP API и единый контракт ошибок | `app/api/main.py` |
| Дополнительные auth-примитивы AI-5 | `app/api/auth.py`, `app/core/security.py` |
| Пользователи и сессии | `app/core/models.py`, `app/storage/repositories/user_repository.py`, `app/storage/repositories/refresh_token_repository.py` |
| Полный цикл сбора | `app/pipeline.py` |
| Связывание продолжений событий | `app/processing/story_linker.py`, `app/storage/repositories/story_repository.py` |
| Ручные Celery-задачи и прогресс | `app/worker.py`, `app/topic_jobs.py` |
| Необязательное расписание | `app/scheduler.py` |
| Источники новостей | `app/discovery/clients/` |
| Встроенный UI | `app/frontend/` |
| Схема БД | `migrations/versions/` |

## Как проходит ручной сбор

```text
POST /topics/{id}/run
  -> Celery task + Redis lock
  -> discovery источников
  -> загрузка и извлечение текста
  -> определение языка и перевод на русский
  -> сохранение статьи и ранняя публикация
  -> пакетные embeddings и Qdrant
  -> DBSCAN-кластеры
  -> story_linker: новый сюжет или продолжение старого
  -> AI-summary статьи/сюжета
  -> GET /jobs/{taskId}: success или понятная ошибка
```

`POST /discovery/search` также сразу возвращает `taskId`; статус доступен в
`GET /discovery/search/{taskId}`. Сейчас это in-memory статус одного API-процесса.
При нескольких репликах его следует перенести в Redis по образцу `topic_jobs.py`.

## Как менять сервис сбора новостей

Новый провайдер добавляется в `app/discovery/clients/` и подключается в
`DiscoveryService`. Он должен только найти и вернуть нормализованные материалы;
сохранение, перевод, summaries, embeddings и stories остаются в pipeline.
Подробный контракт: `docs/discovery-provider.md`.

Это позволяет заменить Miniflux или любой news API без изменений авторизации,
БД, очереди, AI-обработки и frontend.

## Быстрая проверка перед push

```bash
poetry run ruff check app tests
poetry run pytest -q
docker compose config --quiet

cd app/frontend
npm ci
npm run build
```

Для проверки миграций на новой БД выполните `poetry run alembic upgrade head`.
В Git добавляется только `.env.example`; реальный `.env` остаётся локальным.
