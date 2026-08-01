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

Ответ `201`:

```json
{ "id": "42", "email": "user@example.org", "displayName": "user" }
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
{ "taskId": "uuid", "status": "pending|started|success|failure", "result": {} }
```

## News

### `GET /api/news?topic=7&page=1&pageSize=20`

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
      "read": false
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

## Совместимость изменений

Ломающим считается изменение имени/типа поля, статуса ответа, cookie path или семантики пагинации. Такие изменения должны одновременно обновлять:

1. backend schema/endpoint и тесты;
2. этот документ;
3. соответствующий `src/api/*.js`;
4. оба merge request со взаимными ссылками.
