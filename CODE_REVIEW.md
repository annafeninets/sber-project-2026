# Code review — 2026-07-15

## Исправленные блокирующие дефекты

- Fresh Alembic install был невозможен: базовая миграция была пустой, следующая обращалась к отсутствующим таблицам.
- API выполнял Redis/Qdrant connections и загружал embedding-модель на import.
- `/health` всегда сообщал `healthy`, не проверяя зависимости.
- Любой stdout OpenCode, включая уточняющую фразу, считался успешным ответом.
- Отсутствующий project skill молча игнорировался; skill tool не имел явного разрешения.
- Production Compose не содержал API, миграции и healthchecks, публиковал наружу все хранилища и содержал пароли по умолчанию.
- Miniflux использовал ту же БД, что приложение, с риском конфликта схем.
- Ошибки миграций проглатывались, процесс продолжал старт с некорректной схемой.
- Синхронные HTTP-клиенты блокировали asyncio event loop.
- При пропущенном embedding статья сопоставлялась с чужим vector index в кластеризации.
- Ошибка Qdrant после записи в PostgreSQL оставляла статью без механизма повторной индексации.
- Старые тестовые файлы выполняли реальные подключения во время pytest collection; downloader-test ссылался на несуществующий класс.
- Dependency manifest не объявлял часть прямых imports, а `requirements.txt` устанавливал только три пакета.

## Усиление production-контура

- Linux image, LF policy, non-root runtime user, pinned OpenCode version.
- CPU-only PyTorch index и persistent Hugging Face cache.
- Обязательные миграции до старта API.
- Реальные liveness/readiness endpoints.
- Опциональные discovery-ключи, обязательные production secrets, API-key middleware и ограниченный CORS.
- Внутренняя Docker network без host ports для PostgreSQL/Redis/Qdrant.
- Retry неиндексированных PostgreSQL-статей и сохранение Qdrant point id.
- Детерминированные unit-тесты и Ruff configuration.

## Оставшиеся архитектурные задачи

- Вынести долгие discovery/embedding/summarization операции в отдельную очередь workers.
- Добавить cross-run story tracking и политику слияния/закрытия событий.
- Добавить scheduler и distributed lock для периодического discovery.
- Добавить TLS reverse proxy, rate limiting и централизованные metrics/tracing.
- Добавить CI с Docker build, migration-on-empty-DB и integration smoke-test.
