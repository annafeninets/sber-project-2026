# Архитектура backend

## Границы модулей

| Каталог | Ответственность | Чего здесь быть не должно |
|---|---|---|
| `app/api` | HTTP, auth dependencies, валидация, DTO | discovery и ML-циклы |
| `app/discovery` | получение ссылок и метаданных из внешних источников | запись в БД |
| `app/ingestion` | download, extraction, язык, перевод, dedup | HTTP endpoints |
| `app/processing` | embeddings и кластеризация | пользовательские права |
| `app/storage` | клиенты хранилищ и repositories | бизнес-оркестрация |
| `app/pipeline.py` | порядок полного цикла | детали конкретного API-источника |
| `app/worker.py` | Celery entrypoints | периодическое расписание |

## Поток создания темы

```text
Frontend → POST /topics
         → Topic(owner_id=user.id)
         → UserTopic subscription
         → POST /topics/{id}/run
         → Redis lock + Celery task
         → worker.run_topic
         → pipeline.run_discovery_cycle
         → TopicArticle links
         → frontend polling GET /news
```

## Поток статьи

```text
DiscoverySource.fetch
  → raw {url,title,summary,...}
  → downloader/trafilatura
  → language detection
  → OpenCode translation + Russian summary in one request
  → URL + content-hash dedup
  → Article in PostgreSQL
  → user-facing collection task completes
  → semantic queue
  → BGE-M3 vector
  → Qdrant point with article_id
  → DBSCAN cluster
  → new or semantically matching recent Story
```

PostgreSQL является источником истины. Redis-кэш и Qdrant можно восстановить из статей, хотя автоматическая полная команда reindex пока не предоставлена.

## Модель безопасности

Есть два независимых уровня:

1. `X-API-Key` подтверждает, что запрос прошёл через доверенный reverse proxy.
2. Bearer JWT идентифицирует пользователя и используется для проверки владельца/доступа.

Нельзя считать `X-API-Key`, который Nginx добавляет всем браузерным `/api` запросам, пользовательской авторизацией.

Refresh-токен случайный, хранится в браузере только как `HttpOnly` cookie, а в PostgreSQL — только его SHA256. Ротация делает использованный токен недействительным.

## Фоновые задачи

API и workers используют один image, но разные команды. API ставит Celery task и быстро возвращает `202`.

- `worker` слушает очередь `collection`: источники, извлечение, дедупликация и ранняя публикация;
- `ai-worker` слушает очередь `ai`: единый перевод+summary и сохранение готовых пакетов;
- `semantic-worker` слушает очередь `semantic`: BGE-M3, Qdrant, кластеризация и обновление сюжетов.

После извлечения `worker` ставит небольшие пакеты в `ai` и завершает пользовательскую задачу. Каждый готовый AI-пакет ставит продолжение в `semantic`. Поэтому ни внешняя модель, ни медленная CPU-модель не удерживают кнопку сбора и не блокируют следующий запрос. Все очереди запускаются только после явного ручного действия; это не периодический сбор.

В проекте нет Celery Beat и никакого встроенного расписания.

## Story tracking

Каждый кластер имеет центроид embedding-векторов. Перед созданием Story backend ищет недавнюю Story той же темы с cosine similarity не ниже порога. При совпадении новые статьи добавляются к существующей истории, а центроид пересчитывается с учётом прежнего размера.

## Изменение схемы БД

1. Изменить SQLAlchemy model.
2. Создать новый Alembic revision.
3. Проверить upgrade на копии рабочей БД.
4. При возможности реализовать безопасный downgrade.
5. Не редактировать migration, уже применённую другими разработчиками.
