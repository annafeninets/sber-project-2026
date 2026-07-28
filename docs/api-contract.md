# REST API-контракт frontend ↔ backend

Актуальная версия для production-ready веток. В браузере базовый URL — `/api`; Nginx/Vite удаляет этот префикс перед FastAPI.

## Общие правила

- JSON, UTF-8.
- ID сериализуются строками, хотя в PostgreSQL используются integer primary keys.
- Пользовательские endpoints требуют `Authorization: Bearer <accessToken>`.
- Refresh передаётся только в cookie `refresh; HttpOnly; Path=/api/auth`.
- Ошибка имеет вид:

```json
{
  "error": {
    "code": "http_401",
    "message": "Invalid or expired access token",
    "fields": {}
  }
}
```

`fields` присутствует только у ошибок валидации.

## Auth

### `POST /api/auth/register`

```json
{ "email": "user@example.org", "password": "at-least-8-characters" }
```

Ответ `201` одновременно создаёт сессию и устанавливает refresh cookie:

```json
{
  "user": { "id": "42", "email": "user@example.org", "displayName": "user" },
  "accessToken": "eyJ...",
  "tokenType": "bearer",
  "expiresIn": 1200
}
```

`409`, если email уже занят. Старый demo-аккаунт с этим email при первой регистрации получает новый пароль.

### `POST /api/auth/login`

Тело как у регистрации. Ответ:

```json
{ "accessToken": "eyJ...", "tokenType": "bearer", "expiresIn": 1200 }
```

Одновременно устанавливается refresh cookie. При неправильных данных — `401`.

### `POST /api/auth/refresh`

Без тела и Bearer JWT. Требует refresh cookie. Backend отзывает использованный refresh и возвращает новую пару cookie/access.

### `POST /api/auth/logout`

Ответ `204`, refresh отзывается и cookie удаляется.

### `GET /api/auth/me`

```json
{ "id": "42", "email": "user@example.org", "displayName": "user" }
```

### `PUT /api/auth/password`

```json
{ "newPassword": "at-least-8-characters" }
```

Ответ `204`; все refresh-сессии пользователя отзываются.

## Topics

### `GET /api/topics`

Возвращает системные темы и собственные темы пользователя:

```json
[
  {
    "id": "7",
    "name": "Технологии",
    "slug": "7",
    "kind": "fixed",
    "subscribed": true,
    "ownerId": null,
    "lastRunAt": "2026-07-19T10:00:00"
  }
]
```

### `POST /api/topics`

```json
{ "name": "Космос" }
```

Ответ `201` — объект темы с `kind: "user"`, `ownerId` текущего пользователя и `subscribed: true`.

### `DELETE /api/topics/:id`

Ответ `204`. Удалить можно только собственную пользовательскую тему.

### `POST /api/topics/:id/subscribe`

```json
{ "subscribed": true }
```

### `DELETE /api/topics/:id/subscribe`

```json
{ "subscribed": false }
```

### `POST /api/topics/:id/run?limit=20`

Ответ `202`:

```json
{ "topicId": "7", "taskId": "uuid", "status": "queued" }
```

Если тема уже собирается, status равен `already_running`, а `taskId` указывает на существующую задачу.

### `GET /api/jobs/:taskId`

```json
{
  "taskId": "uuid",
  "status": "queued|started|progress|success|failure",
  "phase": "translating",
  "progress": 52,
  "message": "Переводим статьи",
  "result": {}
}
```

## News

### `GET /api/news?topic=7&page=1&pageSize=20&q=&source=&dateFrom=&dateTo=&sort=newest&importantOnly=false`

`newest` сортирует прежде всего по дате публикации, затем по важности. `important` меняет эти ключи местами.

```json
{
  "items": [
    {
      "id": "101",
      "topicId": "7",
      "topic": { "id": "7", "name": "Технологии", "slug": "7" },
      "title": "Заголовок",
      "summary": "Краткое описание.",
      "coverUrl": null,
      "sourceUrl": "https://publisher.example/article",
      "publishedAt": "2026-07-19T10:00:00",
      "source": "Publisher",
      "read": false,
      "importanceScore": 0.72,
      "summaryGeneratedBy": "ai",
      "originalLanguage": "en",
      "translated": true
    }
  ],
  "page": 1,
  "pageSize": 20,
  "total": 35,
  "hasMore": true
}
```

### `GET /api/news/:id`

Дополнительно возвращает:

```json
{ "body": ["Первый абзац", "Второй абзац"] }
```

`body` — только plain-text строки. Frontend не рендерит HTML.

### `POST /api/news/:id/read`

```json
{ "read": true }
```

### `DELETE /api/news/:id/read`

```json
{ "read": false }
```

Обе операции идемпотентны, состояние хранится в PostgreSQL отдельно для каждого пользователя.

## Stories

### `GET /api/stories?topic=7`

Возвращает доступные пользователю сюжеты, отсортированные по дате последней публикации и важности.

### `GET /api/stories/:id`

Возвращает AI-итог сюжета, число публикаций/источников и карточки входящих статей.

### `POST /api/stories/:id/read`

Отмечает последнее обновление сюжета прочитанным. Интерфейс вызывает этот
endpoint только после прокрутки не менее 85% страницы.

### `GET|POST /api/stories/:id/actions`

Хранит сигналы персонализации: открытие, время чтения, глубину прокрутки,
лайк/дизлайк и закладку. В `POST` передаются только изменившиеся поля.

```json
{
  "liked": true,
  "disliked": false,
  "readTimeSeconds": 75,
  "scrollDepth": 0.92
}
```

## Персонализация и уведомления

- `GET|POST /api/triggers`, `DELETE /api/triggers/:id` — темы, за которыми
  пользователь попросил следить;
- `GET /api/notifications?unreadOnly=false&limit=20` — уведомления;
- `POST /api/notifications/:id/read|click` — состояние уведомления;
- `GET /api/digests/:type/latest` — последний готовый дайджест. Поддерживаются
  типы `morning`, `evening`, `ai_weekly`, `politics_daily`, `economy_daily`.

Сбой необязательного дайджеста или аналитики действий не должен блокировать
загрузку сюжета и основную навигацию.

## Совместимость изменений

Ломающим считается изменение имени/типа поля, статуса ответа, cookie path или семантики пагинации. Такие изменения должны одновременно обновлять:

1. backend schema/endpoint и тесты;
2. этот документ;
3. соответствующий `src/api/*.js`;
4. оба merge request со взаимными ссылками.
