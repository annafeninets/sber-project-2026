# AI News Aggregator Frontend

Vue 3 + Vite интерфейс демонстрационного стенда агрегатора новостей.

## Демо-интеграция

Production-сборка запускается контейнером Nginx. Браузер обращается к `/api`, Nginx проксирует запросы в FastAPI и добавляет `X-API-Key` только внутри Docker-сети. Серверный ключ не включается в JavaScript bundle и не передаётся браузеру.

Демо использует существующие backend-модели:

- email создаёт или открывает демонстрационного пользователя;
- темы и подписки хранятся в PostgreSQL;
- после создания темы автоматически запускается фоновый поиск новостей;
- лента загружается из статей выбранной темы;
- статус «прочитано» сохраняется локально в браузере.

Демо-идентификация по email не является production-аутентификацией и не проверяет пароль.

## Запуск всего стенда

Репозитории должны лежать рядом:

```text
ai-news-aggregator-backend/
ai-news-aggregator-frontend/
```

Запуск выполняется из backend:

```bash
docker compose up -d --build
```

Интерфейс: `http://localhost:8080/`.
Проверка backend через proxy: `http://localhost:8080/backend-health`.

## Локальная разработка

```bash
npm ci
$env:BACKEND_API_KEY="ключ backend"  # PowerShell
npm run dev
```

Vite проксирует `/api` на `BACKEND_URL` или `http://localhost:8000` и удаляет префикс `/api` перед запросом к FastAPI.

Mock-режим можно включить явно:

```text
VITE_USE_MOCK=true
```

## Проверка production-сборки

```bash
npm ci
npm run build
```
