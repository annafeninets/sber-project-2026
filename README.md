# Новости — фронтенд

Веб-приложение для чтения новостей по выбранным темам. Пользователь выбирает темы, читает ленты новостей, помечает прочитанное.

## Стек

- **Vite 8** — сборка и dev-сервер
- **Vue 3** — Composition API, `<script setup>`
- **vue-router 4** — роутинг с auth-guard
- **Pinia** — состояние (auth, topics, news)
- **axios** — HTTP-клиент с JWT interceptors и silent refresh
- **Naive UI** — UI-кит со встроенной тёмной темой

## Возможности

- Регистрация и логин (JWT: access в localStorage, refresh в httpOnly cookie)
- Список тем: фиксированные + пользовательские теги
- Подписка/отписка от тем
- Лента новостей по теме с infinite scroll
- Детальная страница новости: обложка, текст параграфами, дата, источник
- Автопометка «прочитано» при долистывании до конца + ручное снятие
- Переключатель светлой/тёмной темы (запоминается в localStorage)
- Защита роутов: только залогиненные пользователи

## Запуск

### Требования

- Node.js ≥ 20.19
- npm

### Установка и dev-режим

```bash
npm install
npm run dev
```

Приложение откроется на `http://localhost:5173/`.

### Mock-режим (без бэкенда)

По умолчанию в dev включён mock — фронт работает без бэкенда на фейковых данных.

В `.env.development`:
```
VITE_API_BASE=/api
VITE_USE_MOCK=true
```

Чтобы подключить реальный бэкенд:
1. Поставь `VITE_USE_MOCK=false`
2. Укажи порт бэка в `vite.config.js` (`server.proxy['/api'].target`)
3. Перезапусти `npm run dev`

В mock-режиме логин принимает любой email и пароль от 8 символов.

### Production-сборка

```bash
npm run build
```

Готовая статика — в `dist/`. Бэкенд может раздавать `dist/` как статику и отвечать на `/api/*` в одном процессе.

Проверить сборку локально:
```bash
npm run preview
```

## Структура проекта

```
src/
├── api/            HTTP-слой (axios instance, auth/topics/news API, mock)
├── stores/         Pinia сторы (auth, topics, news)
├── views/          Страницы (login, register, topics, feed, news, 404)
├── components/     UI-компоненты (header, cards, badges, theme toggle)
├── composables/    Переиспользуемая логика (theme, infinite scroll, read status)
├── router/         Маршруты + auth guard
├── App.vue         Корневой компонент (Naive UI providers)
└── main.js         Точка входа
```

## API-контракт

Полное описание REST API, которое фронт ожидает от бэкенда, — в [`docs/api-contract.md`](docs/api-contract.md). Передай этот файл бэкендеру.

## Документация

- [`docs/superpowers/specs/2026-07-14-news-frontend-design.md`](docs/superpowers/specs/2026-07-14-news-frontend-design.md) — дизайн-спецификация
- [`docs/superpowers/plans/2026-07-14-news-frontend.md`](docs/superpowers/plans/2026-07-14-news-frontend.md) — план реализации
- [`docs/api-contract.md`](docs/api-contract.md) — REST API-контракт для бэкенда

## Интеграция с бэкендом

После сборки `npm run build` отдай бэкендеру папку `dist/`. Бэкенд раздаёт статику и отвечает на `/api/*` — CORS не нужен, refresh-кука работает same-origin.

Альтернатива: фронт на статик-хостинге (Netlify/Vercel), бэк отдельно. В этом случае на бэке нужно настроить CORS с `credentials: true` и `SameSite=None; Secure` для refresh-куки.
