# Production deployment runbook

## До первого запуска

- сервер Linux x86_64 с Docker Compose;
- минимум 8 GiB RAM и запас диска под PostgreSQL/Qdrant/model cache;
- два репозитория лежат рядом;
- DNS указывает на сервер;
- внешний Caddy/Nginx/Traefik завершает TLS и проксирует домен на frontend `8080`;
- порт FastAPI `8000` закрыт firewall либо привязан к `127.0.0.1`;
- `.env` содержит уникальные секреты и `COOKIE_SECURE=true`.

Рекомендуемые значения:

```dotenv
APP_ENV=production
APP_BIND_ADDRESS=127.0.0.1
DEMO_BIND_ADDRESS=127.0.0.1
COOKIE_SECURE=true
CORS_ORIGINS=https://news.example.org
```

Внешний reverse proxy должен передавать `Host`, `X-Forwarded-For` и `X-Forwarded-Proto`.

## Запуск и smoke test

```bash
docker compose config --quiet
docker compose up -d --build
docker compose ps
docker compose logs --tail=100 api worker frontend
curl --fail http://127.0.0.1:8080/backend-health
```

Проверьте через браузер:

1. регистрацию;
2. выход и повторный вход;
3. создание темы;
4. появление Celery task в worker logs;
5. появление статьи;
6. сохранение статуса прочтения после входа с другого браузера.

## Backup

```bash
docker compose exec -T postgres pg_dump -U ai_news -d ai_news -Fc > ai_news-$(date +%F).dump
```

Храните backup вне сервера приложения и периодически проверяйте восстановление.

## Обновление

```bash
git pull --ff-only
docker compose build
docker compose up -d
docker compose ps
docker compose logs --tail=100 api worker
```

Сначала обновляйте обе соседние ветки, затем собирайте Compose из backend. Не запускайте два несовместимых API/frontend контракта.

## Диагностика

```bash
docker compose ps
docker compose logs -f api
docker compose logs -f worker
docker compose exec -T api alembic current
docker compose exec -T api alembic heads
docker compose exec -T redis redis-cli ping
```

- API не стартует: сначала смотрите Alembic и production secret validation.
- Задача остаётся `pending`: проверьте worker и Redis.
- Первый сбор медленный: worker может скачивать BGE-M3 в persistent cache.
- Нет иностранных статей: проверьте OpenCode credentials и worker logs.
- PostgreSQL healthy, но API не подключается после смены пароля: пароль внутри существующего volume не меняется от правки `.env`; синхронизируйте пароль роли, не удаляйте volume.

## Откат

Откат приложения выполняйте на предыдущий Git tag/commit и пересборкой image. Не делайте downgrade БД без проверки совместимости: сначала восстановите backup в отдельной БД и протестируйте.

Команда `docker compose down -v` запрещена для production, поскольку удаляет persistent volumes.
