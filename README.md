# AI News Aggregator — backend и production-стенд

Backend собирает новости из подключаемых источников, извлекает и переводит текст на русский язык, удаляет дубли, строит embeddings, объединяет статьи в события и отдаёт персональные ленты через FastAPI.

Этот репозиторий содержит `docker-compose.yml`, который запускает весь стенд: backend, worker, актуальный Vue frontend из соседнего репозитория, PostgreSQL, Redis, Qdrant и необязательный Miniflux. По умолчанию `FRONTEND_CONTEXT=../ai-news-aggregator-frontend`; каталог `app/frontend` оставлен только как историческая копия и не используется для production-сборки.

> По умолчанию сбор запускается пользователем или оператором вручную. Планировщик из AI-5 сохранён как опция и включается только явным `ENABLE_SCHEDULER=true`.

Что именно перенесено из `feature/AI-5-mergefix`, как это объединено с ускоренным pipeline и где продолжать работу: [docs/ai5-integration.md](docs/ai5-integration.md).

## Что реализовано

- регистрация с Argon2-хэшированием паролей и немедленным созданием сессии;
- вход по email и паролю;
- access JWT с ограниченным временем жизни;
- ротируемый refresh-токен в `HttpOnly` cookie;
- системные и приватные пользовательские темы;
- onboarding со стартовыми темами без скрытого запуска сбора;
- подписки и серверный статус прочтения статей;
- ручная постановка долгого сбора в Celery worker;
- ранняя публикация русскоязычных статей до завершения AI-обработки;
- один AI-запрос на пакет одновременно переводит и суммаризирует статьи;
- отдельные Celery-очереди для сбора, AI-перевода и тяжёлого смыслового индекса;
- подробный прогресс поиска, перевода, AI-summary, индексации и группировки;
- защита от одновременного повторного запуска одной темы;
- RSS и подключаемые поисковые/news API за единым discovery-интерфейсом;
- извлечение текста, определение языка, перевод на русский и AI-summary каждой статьи;
- дедупликация по URL и SHA256 содержимого;
- embeddings `BAAI/bge-m3` и семантический поиск в Qdrant;
- DBSCAN-кластеризация и продолжение существующих событий между запусками;
- страницы сюжетов с отдельным AI-итогом и несколькими источниками;
- поиск и фильтры ленты; дата публикации — основной ключ сортировки, важность — дополнительный;
- Alembic-миграции и автоматическое применение миграций перед запуском API;
- единый Docker Compose production-стенд.

## Архитектура

```text
Браузер
   │ /api + access JWT; refresh только в HttpOnly cookie
   ▼
Nginx (frontend)
   │ добавляет внутренний X-API-Key
   ▼
FastAPI ───────────────► PostgreSQL
   │                         пользователи, темы, подписки,
   │ Celery task             статьи, события, refresh/read state
   ▼
Redis broker/cache
   ├── collection → download → extract → ранняя публикация
   ├── ai         → translation+summary → PostgreSQL
   └── semantic   → BGE-M3 → Qdrant → DBSCAN → Story
```

Подробнее: [docs/architecture.md](docs/architecture.md).

## Сервисы Docker Compose

| Сервис | Назначение | Порт хоста |
|---|---|---|
| `frontend` | Vue SPA и Nginx reverse proxy | `8080` |
| `api` | FastAPI; короткие HTTP-запросы | `8000` |
| `worker` | быстрая очередь: поиск, извлечение и ранняя публикация | нет |
| `ai-worker` | единый перевод+summary небольшими пакетами | нет |
| `semantic-worker` | тяжёлая очередь: BGE-M3, Qdrant и сюжеты | нет |
| `postgres` | основная БД | нет |
| `redis` | Celery broker, locks и кэш | нет |
| `qdrant` | векторный индекс | нет |

PostgreSQL, Redis и Qdrant доступны только во внутренней Docker-сети. Данные и Hugging Face/OpenCode cache находятся в named volumes.

## Первый запуск

Требования: Docker Engine с Compose plugin, Git и не менее 8 GiB свободной RAM. Первый ML-запуск скачивает BGE-M3 и занимает больше времени.

```bash
git clone --branch feature/faster-collection \
  https://gitlab2.sberlab.nsu.ru/ai-news-aggregator/ai-news-aggregator-backend.git

git clone --branch feature/faster-collection \
  https://gitlab2.sberlab.nsu.ru/ai-news-aggregator/ai-news-aggregator-frontend.git

cd ai-news-aggregator-backend
cp .env.example .env
```

Создайте секреты, например:

```bash
openssl rand -base64 48   # POSTGRES_PASSWORD
openssl rand -base64 48   # API_KEY
openssl rand -base64 48   # JWT_SECRET
openssl rand -base64 48   # MINIFLUX_DB_PASSWORD
openssl rand -base64 48   # MINIFLUX_ADMIN_PASSWORD
```

Запишите разные значения в `.env`, затем:

```bash
docker compose config --quiet
docker compose up -d --build
docker compose ps
curl http://127.0.0.1:8000/health
curl http://127.0.0.1:8080/backend-health
```

Интерфейс: `http://localhost:8080`.

Для локального HTTP установите `COOKIE_SECURE=false`. На сервере с HTTPS обязательно оставьте `COOKIE_SECURE=true`.

## Основные переменные окружения

| Переменная | Обязательна | Назначение |
|---|---:|---|
| `POSTGRES_PASSWORD` | да | пароль PostgreSQL |
| `API_KEY` | да | внутренний ключ Nginx → FastAPI |
| `JWT_SECRET` | да | подпись пользовательских access-токенов, минимум 32 случайных символа |
| `COOKIE_SECURE` | production | разрешает отправку refresh-cookie только по HTTPS |
| `CORS_ORIGINS` | да | точный список разрешённых origins через запятую |
| `OPENCODE_MODEL` | да | модель перевода и дайджеста в формате `provider/model` |
| `*_API_KEY` discovery-провайдеров | нет | без них продолжает работать RSS |

Полный шаблон находится в [.env.example](.env.example). Реальный `.env` игнорируется Git и никогда не должен попадать в коммит.

## Авторизация

1. `POST /auth/register` создаёт пользователя и сохраняет только Argon2 hash.
2. `POST /auth/login` возвращает access JWT и устанавливает случайный refresh-токен в `HttpOnly` cookie.
3. Frontend передаёт access JWT в `Authorization: Bearer ...`.
4. После `401` frontend один раз вызывает `/auth/refresh`, backend ротирует refresh-токен и повторяет исходный запрос.
5. `POST /auth/logout` отзывает refresh-токен и удаляет cookie.

В БД хранится SHA256 refresh-токена, а не сам секрет. Старые demo-пользователи получают специальный невалидный hash. При первой регистрации с прежним email аккаунт безопасно переводится на парольную схему.

## Ручной сбор новостей

Русскоязычные статьи сохраняются и становятся доступны в ленте сразу после извлечения. Пользовательская задача завершается после поиска: один AI-запрос на небольшой пакет в независимой очереди `ai` одновременно переводит иностранные материалы и создаёт краткие содержания всех статей. Frontend продолжает добавлять готовые переводы без блокировки кнопки. Embeddings, Qdrant и группировка сюжетов выполняются в очереди `semantic`.

```text
POST /topics/{id}/run → 202 { taskId, status: "queued" }
                       ↓
GET /jobs/{taskId} → pending | started | success | failure
```

API не выполняет ML/discovery внутри HTTP-процесса. Задача попадает в Redis и выполняется контейнером `worker`. Redis-lock не позволяет поставить один и тот же topic одновременно несколько раз. Тяжёлый `semantic-worker` не влияет на готовность ленты и не блокирует новые задачи очереди `collection`.

Подробное описание быстрого пути, прогресса и диагностики: [docs/fast-collection.md](docs/fast-collection.md).

Логи:

```bash
docker compose logs -f api worker ai-worker semantic-worker
```

Повторный ручной запуск:

```bash
docker compose restart worker
```

## Разработка backend без полного Compose

Инфраструктуру всё равно удобно поднять контейнерами. Установите Python 3.11–3.13 и Poetry:

```bash
poetry install --with dev
poetry run alembic upgrade head
poetry run uvicorn app.api.main:app --reload
poetry run celery -A app.worker.celery_app worker --loglevel=INFO --pool=solo
```

На Windows Celery запускайте с `--pool=solo`. На Linux production используется стандартный prefork pool.

Проверки перед коммитом:

```bash
poetry run ruff check app tests scripts migrations
poetry run ruff format --check app tests scripts migrations
poetry run pytest -q
python -m compileall -q app migrations scripts tests
```

## API

В development Swagger доступен на `/docs`. В production Swagger и ReDoc отключены.

Основные пользовательские endpoints:

| Метод | Путь | Назначение |
|---|---|---|
| POST | `/auth/register` | регистрация |
| POST | `/auth/login` | access + refresh session |
| POST | `/auth/refresh` | ротация сессии |
| POST | `/auth/logout` | выход |
| GET | `/auth/me` | текущий пользователь |
| PUT | `/auth/password` | смена пароля текущего пользователя |
| GET/POST | `/topics` | список/создание тем |
| POST/DELETE | `/topics/{id}/subscribe` | подписка |
| DELETE | `/topics/{id}` | удалить свою тему |
| POST | `/topics/{id}/run` | вручную собрать новости |
| GET | `/jobs/{taskId}` | состояние Celery-задачи |
| GET | `/news?topic=&page=&pageSize=&q=&source=&dateFrom=&dateTo=&sort=` | лента, поиск и фильтры |
| GET | `/news/{id}` | статья |
| POST/DELETE | `/news/{id}/read` | статус прочтения |
| GET | `/stories` | доступные пользователю сюжеты |
| GET | `/stories/{id}` | AI-итог и публикации сюжета |
| GET | `/search?query=` | семантический поиск |

Все endpoints кроме health требуют внутренний `X-API-Key`; пользовательские данные дополнительно требуют Bearer JWT. В штатной схеме браузер не знает `X-API-Key`: его добавляет Nginx.

## Замена сервиса сбора новостей

Discovery намеренно изолирован от ingestion, ML, БД, очереди и API. Инструкция для разработчика нового провайдера: [docs/discovery-provider.md](docs/discovery-provider.md).

Ключевое правило: новый сервис должен вернуть нормализованный список найденных материалов и не должен самостоятельно сохранять их в PostgreSQL или Qdrant.

## Обновление сервера

```bash
git pull --ff-only
docker compose build
docker compose up -d
docker compose ps
docker compose logs --tail=100 api worker
```

API применяет миграции до старта. Если миграция завершается ошибкой, API не запускается — это защищает приложение от работы на несовместимой схеме.

Перед обновлением рабочей БД сделайте backup:

```bash
docker compose exec -T postgres \
  pg_dump -U ai_news -d ai_news -Fc > ai_news.dump
```

Не выполняйте `docker compose down -v` на сервере: `-v` удаляет данные PostgreSQL, Redis и Qdrant.

Подробный production runbook: [docs/deployment.md](docs/deployment.md).

SSH, ежедневные backup и проверка дампов: [docs/operations.md](docs/operations.md).

## Командная работа

- Не коммитьте `.env`, ключи, дампы БД и model cache.
- Миграции добавляйте новым Alembic revision; не переписывайте уже применённые revision.
- Discovery-провайдеры должны соответствовать единому контракту.
- Frontend и backend меняются в отдельных репозиториях; связанный merge request должен ссылаться на второй MR.
- Перед push запускайте backend-тесты и frontend `npm run build`.

История архитектурных решений и границы модулей описаны в [docs/architecture.md](docs/architecture.md).
