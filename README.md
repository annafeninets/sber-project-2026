# AI News Aggregator Backend

FastAPI-сервис собирает новости на разных языках из RSS и подключаемых поисковых API, переводит материалы на русский через настроенную модель OpenCode, сохраняет статьи в PostgreSQL, строит embeddings в Qdrant, группирует материалы в события и формирует русские дайджесты.

## Архитектура

```text
Multilingual discovery -> extract -> OpenCode translation -> dedup -> BAAI/bge-m3
                                      |                                |
                                   Redis                            Qdrant
                                                                       |
                                                       DBSCAN/stories -> PostgreSQL
                                                                       |
                                                         OpenCode + project skill
```

Сервисы production-compose:

- `api` — FastAPI и OpenCode CLI;
- `frontend` — production-сборка Vue, которую раздаёт Nginx с same-origin прокси `/api`;
- `postgres` — основное реляционное хранилище;
- `redis` — URL/feed/embedding cache;
- `qdrant` — векторный индекс.

PostgreSQL, Redis и Qdrant не публикуют порты на хост. API запускается непривилегированным пользователем контейнера и по умолчанию доступен на порту `8000`, демо-интерфейс — на `8080`. Перед каждым стартом API автоматически выполняется `alembic upgrade head`; при ошибке миграции API не запускается.

## Запуск в Docker

Нужны Docker Engine с Compose plugin и минимум около 8 GiB RAM. Первый embedding-запрос скачает модель `BAAI/bge-m3` в persistent volume.

```bash
cp .env.example .env
# Замените POSTGRES_PASSWORD и API_KEY, настройте CORS_ORIGINS.
docker compose build
docker compose up -d
docker compose ps
curl http://127.0.0.1:8000/health
curl http://127.0.0.1:8080/backend-health
```

Все пути, line endings и команды контейнера совместимы с Linux x86_64. PyTorch устанавливается из официального CPU-only index — GPU/CUDA для сервиса не нужны.

## Конфигурация

Основные переменные находятся в [.env.example](.env.example):

- `POSTGRES_PASSWORD` и `API_KEY` обязательны для Compose;
- `CORS_ORIGINS` — разрешённые origins через запятую;
- `OPENCODE_MODEL` — модель в формате `provider/model`;
- `OPENCODE_TIMEOUT_SECONDS`, `OPENCODE_MAX_ATTEMPTS` — timeout и число попыток;
- ключи discovery-провайдеров опциональны; без них остаются RSS-источники.

Для OpenCode Go ключ добавляется в persistent volume контейнера стандартной командой `opencode auth login -p opencode-go -m 'API Key'`. Модель `opencode-go/qwen3.7-plus` вызывается через официальный Go endpoint: это обходит зависание CLI-транспорта в Docker, но использует те же сохранённые credentials и выбранную модель.

Discovery запрашивает несколько локалей Bing News и принимает материалы на разных языках. Нерусская статья перед сохранением переводится на русский; поле `language` становится `ru`, исходный язык остаётся в `original_language`, а `url` всегда ведёт на оригинал. Если перевод не прошёл строгую JSON/языковую валидацию, иностранный текст не публикуется.

Если `API_KEY` задан, все пути кроме health/docs требуют заголовок:

```text
X-API-Key: <API_KEY>
```

В production Swagger/ReDoc отключены.

## Суммаризация и skill

Project skill хранится в `.opencode/skills/news-event-summary/SKILL.md`. `opencode.json` явно разрешает skill tool, а `AGENTS.md` описывает правило для task-workspace.

Backend дополнительно встраивает полный текст skill в `TASK.md`. Поэтому результат не зависит от того, решит ли модель самостоятельно вызвать skill tool. Ответ проверяется до возврата клиенту:

- запрещены уточняющие вопросы и разговорные ответы;
- обязательны разделы дайджеста, нумерация и URL источников;
- контролируется `top_k`;
- битые/CJK-фрагменты отклоняются;
- при ошибке формата выполняется повторная генерация, затем возвращается `502`.

Пример:

```bash
curl -X POST http://127.0.0.1:8000/summarize-news \
  -H 'Content-Type: application/json' \
  -H "X-API-Key: $API_KEY" \
  --data '{"articles":[{"title":"Example release","url":"https://example.com/news"}],"top_k":3}'
```

## Проверки

```bash
poetry install --with dev
poetry run ruff check app tests scripts migrations
poetry run ruff format --check app tests scripts migrations
poetry run pytest -q
python -m compileall -q app migrations scripts tests
```

Проверка чистой БД и production-стека:

```bash
docker compose down -v
docker compose up -d --build
docker compose ps
docker compose exec -T postgres psql -U ai_news -d ai_news -c '\dt'
```

`down -v` удаляет данные и допустим только для тестового окружения.

## Эксплуатация

```bash
docker compose logs -f api
docker compose restart api
docker compose pull postgres redis qdrant
docker compose up -d --build
```

Если persistent volume PostgreSQL был создан с одним `POSTGRES_PASSWORD`, а затем пароль в `.env` изменили, контейнер базы останется healthy, но API не сможет применить миграции. Нельзя удалять volume с рабочими данными. Нужно вернуть исходный пароль либо синхронизировать пароль роли PostgreSQL с `.env`, после чего пересоздать API. Проверка успешного запуска:

```bash
docker compose logs api | grep 'Database migrations are current'
docker compose exec -T api alembic current
docker compose exec -T api alembic heads
```

Каталог фронтенда должен находиться рядом с backend в `../ai-news-aggregator-frontend`; другой путь задаётся через `FRONTEND_CONTEXT`. Демо-логин идентифицирует пользователя по email и предназначен только для демонстрационного стенда, а не для публичного production-доступа.

После создания темы frontend запускает фоновый discovery через `POST /topics/{id}/run`. API отвечает `202` сразу, а интерфейс опрашивает ленту до появления первых статей. Для поиска по произвольной теме без внешнего API-ключа используется Bing News RSS; настроенные поисковые провайдеры продолжают работать параллельно.

Для публичного production-домена следует поставить перед портом `8000` reverse proxy (Caddy/Nginx/Traefik) с TLS и оставить API key включённым.

## Известные ограничения

- Story-tracking между разными discovery-запусками пока не реализован: похожее продолжающееся событие может создать новую story.
- Discovery-задачи запускаются в процессе API; для высокой нагрузки нужен отдельный worker/queue.
- Планировщик периодического discovery не включён.
- Первый embedding-запрос медленный из-за скачивания и загрузки BGE-M3.
- Сбор иностранных материалов зависит от доступности настроенной OpenCode-модели; при временной ошибке такой пакет будет повторён следующим запуском discovery.
