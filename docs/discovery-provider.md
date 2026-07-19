# Как заменить или добавить сервис сбора новостей

Этот документ предназначен разработчику discovery-сервиса. Остальная система не должна зависеть от SDK конкретного поставщика.

## Точка интеграции

Контракт объявлен в `app/discovery/base.py`:

```python
class DiscoverySource(ABC):
    async def fetch(self, query: str | None = None, limit: int = 100) -> list[dict]: ...

    @property
    def source_type(self) -> SourceType: ...
```

Оркестратор источников находится в `app/discovery/clients/service.py`. Он:

- вызывает источники параллельно;
- ограничивает время одного источника;
- изолирует ошибку одного провайдера;
- удаляет одинаковые URL;
- применяет общий итоговый `limit`.

## Формат результата

Минимальный элемент:

```python
{
    "url": "https://publisher.example/article",
    "title": "Article title",
}
```

Рекомендуемые поля:

```python
{
    "url": "https://publisher.example/article",   # обязательный canonical URL
    "title": "Article title",                     # обязательный непустой заголовок
    "summary": "Feed/API description",            # fallback, если страницу нельзя скачать
    "description": "Alternative description",
    "source": "Publisher name",
    "published_date": "2026-07-19T10:30:00Z",
}
```

Не возвращайте HTML как окончательный `text`: ingestion сам скачивает оригинал и использует `trafilatura`. `summary` может содержать HTML — fallback очищает теги.

## Семантика `query`

- Поисковый источник использует непустой `query` как поисковую фразу.
- Feed-источник может игнорировать `query` и вернуть последние материалы.
- При `query=None` поисковый источник может вернуть пустой список.
- Метод обязан соблюдать `limit` или возвращать меньше.

## Пошаговое добавление адаптера

1. Создать `app/discovery/clients/new_provider.py`.
2. Реализовать `DiscoverySource`.
3. Читать ключ только из `settings`, не из захардкоженной строки.
4. Использовать async HTTP-клиент и разумный внутренний timeout.
5. Преобразовать ответ поставщика в общий словарь.
6. Добавить instance в `DiscoveryService.sources`.
7. Добавить переменную в `Settings`, `.env.example` и `docker-compose.yml`.
8. Написать unit-тест с замоканным HTTP-ответом.
9. Проверить отсутствие ключа: источник должен вернуть `[]`, а не ломать весь цикл.

Минимальный шаблон:

```python
class NewProvider(DiscoverySource):
    @property
    def source_type(self) -> SourceType:
        return SourceType.SEARCH_API

    async def fetch(self, query: str | None = None, limit: int = 100) -> list[dict]:
        if not settings.NEW_PROVIDER_API_KEY or not query:
            return []
        response = await self.client.get(...)
        response.raise_for_status()
        return [normalize(item) for item in response.json()["items"][:limit]]
```

## Что провайдер делать не должен

- сохранять Article или Topic в PostgreSQL;
- писать embeddings в Qdrant;
- переводить текст;
- запускать OpenCode;
- сам создавать Celery tasks;
- скрывать ошибку формата данных без логирования;
- возвращать URL поисковой выдачи вместо ссылки на оригинальную статью.

## Проверка интеграции

```bash
poetry run pytest tests/test_discovery_clients.py -q
poetry run ruff check app/discovery tests/test_discovery_clients.py
```

Для ручного end-to-end теста создайте отдельную тему в UI и нажмите «Искать новости», затем смотрите:

```bash
docker compose logs -f worker
```

В логах должно быть видно количество материалов каждого источника. Ошибка нового провайдера не должна останавливать остальные источники.
