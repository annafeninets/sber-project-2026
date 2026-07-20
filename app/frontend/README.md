# Встроенный frontend AI News Aggregator

Vue 3 + Vite интерфейс, перенесённый из `feature/AI-5-mergefix` и подключённый к
актуальному backend API. Это полноценный frontend, а не прежний demo-login:
пароль проверяется backend, access JWT хранится в браузере, refresh-токен — в
`HttpOnly` cookie.

## Основные каталоги

```text
src/api/          HTTP-контракты auth, topics и news
src/stores/       Pinia-состояние пользователя, тем и ленты
src/views/        страницы входа, регистрации, тем, ленты и новости
src/components/   переиспользуемые карточки и layout
nginx/            production proxy /api -> FastAPI
```

## Запуск вместе с backend

Из корня backend:

```bash
cp .env.example .env
# заполнить обязательные секреты
docker compose up -d --build
```

Интерфейс: `http://localhost:8080/`.
Проверка backend через proxy: `http://localhost:8080/backend-health`.

Nginx добавляет `X-API-Key` только внутри Docker-сети. Ключ не попадает в
JavaScript bundle и не передаётся браузеру.

## Локальная разработка

```bash
npm ci
$env:BACKEND_API_KEY="локальный API_KEY"  # PowerShell
npm run dev
```

Vite проксирует `/api` на `BACKEND_URL` или `http://localhost:8000` и добавляет
`X-API-Key` из `BACKEND_API_KEY`. Backend и его инфраструктура должны быть
запущены отдельно.

Mock-режим включается только явно:

```text
VITE_USE_MOCK=true
```

## Контракты backend

- `/auth/register`, `/auth/login`, `/auth/refresh`, `/auth/logout`, `/auth/me`;
- `/topics`, `/topics/{id}/subscribe`, `/topics/{id}/run`;
- `/news?topic=...`, `/news/{id}`, `/news/{id}/read`.

Полный контракт находится в `docs/api-contract.md`. При изменении ответа backend
сначала обновите функции в `src/api`, а компоненты оставьте независимыми от raw
формата HTTP.

## Проверка перед push

```bash
npm ci
npm run build
docker build -t ai-news-frontend-check .
```
