# AI News Aggregator — frontend

Production frontend агрегатора новостей на Vue 3. Интерфейс работает с реальными пользовательскими сессиями и данными backend; mock/demo API удалён.

## Возможности

- регистрация и вход по email/паролю;
- автоматическое обновление истёкшего access JWT;
- список системных и собственных тем;
- подписка и отписка;
- создание/удаление своей темы;
- ручной запуск сбора новостей;
- ожидание результата фоновой Celery-задачи;
- постраничная лента и infinite scroll;
- детальный просмотр и ссылка на оригинал;
- серверный статус «прочитано»;
- светлая и тёмная тема.

## Технологии

- Vue 3 Composition API;
- Vite;
- Vue Router;
- Pinia;
- Axios;
- Naive UI;
- Nginx для production SPA и reverse proxy.

## Структура

```text
src/
  api/           HTTP-клиент и небольшие функции API
  stores/        состояние auth/topics/news
  router/        маршруты и auth guard
  views/         страницы
  components/    переиспользуемый UI
  composables/   theme, read status, infinite scroll
nginx/           production reverse proxy template
docs/            API-контракт и командная документация
```

Правило разделения ответственности:

- `views` управляют пользовательским сценарием;
- `stores` хранят состояние и координируют запросы;
- `api` знает URL и wire format;
- компоненты не должны напрямую вызывать Axios.

## Как работает авторизация

После логина backend возвращает короткоживущий access JWT. Он хранится в `localStorage` и передаётся как `Authorization: Bearer ...`.

Refresh-токен JavaScript не видит: backend устанавливает его как `HttpOnly` cookie. Если обычный запрос получает `401`, interceptor в `src/api/http.js`:

1. один раз вызывает `POST /auth/refresh`;
2. сохраняет новый access JWT;
3. повторяет исходный запрос;
4. при неудаче очищает сессию и переводит пользователя на `/login`.

`X-API-Key` отсутствует в frontend bundle. В production его добавляет Nginx, а в development — Vite proxy из серверной переменной `BACKEND_API_KEY`.

## Локальная разработка

Сначала поднимите backend-инфраструктуру и API. Затем:

```powershell
npm ci
$env:BACKEND_URL="http://localhost:8000"
$env:BACKEND_API_KEY="тот-же-API_KEY-что-в-backend-env"
npm run dev
```

Vite откроет локальный адрес и будет проксировать `/api/*` в backend, удаляя префикс `/api`.

Файл `.env.development` содержит только безопасный публичный `VITE_API_BASE=/api`. Никогда не создавайте переменную `VITE_API_KEY`: всё с префиксом `VITE_` попадает в браузерный bundle.

## Production-сборка

```bash
npm ci
npm run build
```

Результат находится в `dist/`. Dockerfile выполняет этот build и копирует файлы в Nginx image.

Полный стенд запускается из соседнего backend-репозитория:

```bash
cd ../ai-news-aggregator-backend
docker compose up -d --build
```

По умолчанию интерфейс доступен на `http://localhost:8080`.

## Маршруты UI

| Путь | Страница | Доступ |
|---|---|---|
| `/login` | вход | гость |
| `/register` | регистрация | гость |
| `/` | темы | пользователь |
| `/topics/:topicId` | лента темы | пользователь |
| `/news/:newsId` | статья | пользователь |

Router guard не является защитой данных: настоящая проверка JWT и прав всегда выполняется backend.

## Работа с темой

Создание темы состоит из двух явных действий:

1. `POST /topics` создаёт приватную тему и подписывает текущего пользователя.
2. `POST /topics/{id}/run` ставит ручной сбор в worker.

Если лента пуста, `FeedView` опрашивает `/news` до появления материалов. Автоматического периодического сбора нет.

## Контракт с backend

Актуальный контракт находится в [docs/api-contract.md](docs/api-contract.md). При изменении backend response сначала обновите контракт, затем `src/api/*`, и только после этого store/view.

## Проверки перед коммитом

```bash
npm ci
npm run build
```

Также вручную проверьте:

- register → logout → login;
- refresh после истечения/подмены access-токена;
- создание и удаление пользовательской темы;
- подписку на системную тему;
- ручной сбор;
- прочитанность после перезагрузки страницы.

## Частые проблемы

### После логина сразу возвращает на `/login`

Проверьте `JWT_SECRET`, время на сервере, cookie path и наличие `BACKEND_API_KEY` у Vite proxy.

### Refresh работает локально, но не на сервере

Для HTTPS нужны `COOKIE_SECURE=true` и корректный внешний reverse proxy. Браузер должен обращаться к frontend и `/api` на одном origin.

### Получаем `invalid_api_key`

Frontend не отправляет ключ сам. Проверьте, что Nginx получил `API_KEY` через Compose либо что Vite запущен с `BACKEND_API_KEY`.

### Тема создана, но новостей пока нет

Смотрите `docker compose logs -f worker`. Первый запуск может скачивать embedding-модель; источники также могут вернуть пустой результат или потребовать API key.

## Командная работа

- Не коммитьте `node_modules`, `dist`, секреты и локальные логи.
- Не вызывайте HTTP напрямую из `.vue` компонентов — добавляйте функцию в `src/api` и action в store.
- Связанные изменения API оформляйте парой merge requests frontend/backend.
- В описании MR указывайте ручной сценарий проверки и ссылку на обновлённый контракт.
