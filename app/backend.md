# Backend — что реализовано

## Архитектура

```
Discovery (8 источников) → Ingestion (скачивание/извлечение/дедуп)
    → Embeddings (BAAI/bge-m3) → Qdrant (векторный поиск)
    → Clustering (DBSCAN) → Stories (Postgres)
    → Topics / Users (подписки, персональная лента)
    → FastAPI (единая точка доступа)
```

Центральный оркестратор всего цикла — `app/pipeline.py`. Его используют:
- CLI (`app/main.py`, `app/run_discovery.py`, `scripts/seed_system_topics.py`)
- API (`/discovery/search`, `/discovery/run-topics`, `/topics/{id}/run`)
- (тут есть временные файлы, использовавшиеся чисто для прогона определённых этапов)

## Discovery layer

8 источников за единым интерфейсом `fetch(query: Optional[str], limit: int)`:

| Источник | Тип | Требует query |
|---|---|---|
| RSS (`rss_client.py`) | фид | нет |
| SearchApi.io | поиск | да (без query пропускает себя) |
| Tavily | поиск | да |
| Serper (Google) | поиск | да |
| TheNewsAPI | фид | нет |
| CurrentsAPI | фид | нет (лимит 20/запрос на free-тарифе) |
| MediaCloud | поиск/фид | нет (нужен `MEDIACLOUD_COLLECTION_IDS` в `.env`) |
| Miniflux | фид (self-hosted) | нет (нужен свой инстанс) |

Дедупликация: по URL (Redis-кэш + Postgres) и по SHA256-хэшу контента.

### Два режима работы
1. **Поиск по запросу пользователя** — `POST /discovery/search {"query": "..."}`. Находит/создаёт `Topic` под этот query, статьи копятся в его пул при повторных запросах.
2. **База топиков** — `Topic(is_system=True)` создаются при сидинге (`scripts/seed_system_topics.py`, 17 стартовых тем(планируется потом доделать, чтобы она не пересоздавалась при каждом прогоне)), пользователь подписывается через `POST /users/{id}/topics/{topic_id}`. Плановый прогон — `POST /discovery/run-topics`.

## Ingestion

`app/ingestion/`: скачивание (`downloader.py`, с проверкой Content-Type — не-HTML пропускается) → извлечение текста (`extractor.py`, trafilatura) → детект языка → пакетный перевод нерусских статей через выбранную модель OpenCode → SHA256-хэш → сохранение в Postgres с защитой от переполнения полей. Пользовательский текст хранится на русском, исходный язык — в `original_language`, ссылка ведёт на оригинал.

## Хранилища

- **Postgres** (SQLAlchemy 2.0, `Mapped`/`mapped_column`, Alembic-миграции): `articles`, `stories`+`story_articles`, `topics`+`topic_articles`, `users`+`user_topics`
- **Redis**: кэш URL и embedding-кэш
- **Qdrant**: векторное хранилище (`news_articles`), payload включает `article_id` для связи с Postgres

## Processing

- Embeddings: `BAAI/bge-m3` (`app/processing/embeddings.py`)
- Кластеризация: DBSCAN (`app/processing/clustering.py`) → результат сохраняется как `Story` в Postgres
- **Не реализовано**: `keywords.py`, `ner.py`, `summarizer.py`, `topics.py` (файлы-заглушки)

## API (`app/api/main.py`)

| Метод | Путь | Что делает |
|---|---|---|
| GET | `/articles` | последние статьи (фильтр по source/language) |
| GET | `/stories` | сохранённые истории (кластеры) |
| GET | `/search` | семантический поиск через Qdrant |
| POST | `/discovery/search` | discovery по запросу пользователя |
| POST | `/topics` | создать топик |
| GET | `/topics` | список топиков |
| GET | `/topics/{id}/articles` | статьи топика |
| PATCH | `/topics/{id}` | вкл/выкл топик |
| DELETE | `/topics/{id}` | удалить топик |
| POST | `/topics/{id}/run` | прогнать discovery по топику сейчас |
| POST | `/discovery/run-topics` | прогнать все активные топики (фон) |
| POST | `/users` | создать/получить пользователя по email |
| GET | `/users/{id}` | получить пользователя |
| POST/DELETE | `/users/{id}/topics/{topic_id}` | подписка/отписка |
| GET | `/users/{id}/topics` | топики пользователя |
| GET | `/users/{id}/feed` | персональная лента |
| GET | `/health` | healthcheck |


## Известные ограничения

- `Story` пересоздаётся каждым прогоном discovery — статьи о продолжающемся событии из разных прогонов не объединяются в одну историю автоматически (нет сквозного story-tracking по схожести эмбеддингов)
- `POST /discovery/search` синхронный — держит HTTP-запрос на всё время пайплайна (десятки секунд)
