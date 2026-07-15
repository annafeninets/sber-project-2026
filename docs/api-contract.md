npm run dev# REST API-контракт (frontend ↔ backend)

**Назначение:** этот документ описывает все REST-эндпоинты, которые фронтенд ожидает от бэкенда.
**Версия:** 1.0 (от 2026-07-14)
**Базовый URL:** `/api` (в dev проксируется Vite-прокси на адрес бэка; в prod — same-origin, бэк раздаёт статику фронта)
**Формат:** JSON в теле запроса и ответа. Кодировка UTF-8.

---

## 0. Общие соглашения

### 0.1. Авторизация
- Используется **JWT** с парой access + refresh.
- **access-токен** передаётся в заголовке каждого запроса, требующего авторизацию:
  ```
  Authorization: Bearer <accessToken>
  ```
  Срок жизни access-токена — короткий (15–30 мин).
- **refresh-токен** хранится **только** в `httpOnly` cookie и **никогда** не читается JavaScript'ом фронта. Бэк читает его из cookie при запросе на `/api/auth/refresh`.
- Cookie-параметры refresh-токена:
  ```
  Set-Cookie: refresh=<token>; HttpOnly; SameSite=Strict; Path=/api/auth; Max-Age=<...>; Secure (в prod)
  ```

### 0.2. Формат ошибок
Все ошибки возвращают единый формат:
```json
{
  "error": {
    "code": "string_code",
    "message": "Человекочитаемое сообщение",
    "fields": { "email": "уже занят" }   // опционально, для 400 валидаций
  }
}
```
HTTP-статусы:
- `400` — ошибка валидации / некорректный запрос (см. `error.fields`).
- `401` — access-токен отсутствует/невалиден. Фронт попытается silent refresh.
- `403` — аутентифицирован, но нет прав на действие (например, удалить чужой тег).
- `404` — ресурс не найден.
- `409` — конфликт (например, дубликат email при регистрации).
- `500` — внутренняя ошибка сервера.

### 0.3. Идентификаторы
- Все `id` — строки (UUID v4), например `"f3a2c1..."`.
- `slug` — kebab-case строка для URL-человеческих путей (опционально в ответах, фронт ходит по `id`).

### 0.4. Даты
Все даты/время — ISO 8601 UTC, например `"2026-07-14T09:30:00Z"`. Фронт форматирует для отображения.

---

## 1. Авторизация (`/api/auth/*`)

### 1.1. Регистрация
`POST /api/auth/register`

**Тело запроса:**
```json
{ "email": "user@example.com", "password": "secret123" }
```
**Валидация (на бэке):**
- `email` — валидный email, обязателен.
- `password` — минимум 8 символов, обязателен.

**Успех — `201 Created`:**
```json
{ "id": "uuid", "email": "user@example.com" }
```
**Ошибки:**
- `409` `{ code: "email_taken", message: "Email уже зарегистрирован" }`
- `400` с `fields` для невалидных полей.

После регистрации фронт сразу логинит пользователя через 1.2.

---

### 1.2. Логин
`POST /api/auth/login`

**Тело запроса:**
```json
{ "email": "user@example.com", "password": "secret123" }
```
**Успех — `200 OK`:**
```
Set-Cookie: refresh=<token>; HttpOnly; SameSite=Strict; Path=/api/auth; Max-Age=2592000; Secure
```
```json
{ "accessToken": "eyJhbGciOi..." }
```
**Ошибки:**
- `401` `{ code: "invalid_credentials", message: "Неверный email или пароль" }`
- `400` с `fields`.

Фронт сохраняет `accessToken` в `localStorage` под ключом `news_access_token`.

---

### 1.3. Silent refresh
`POST /api/auth/refresh`

**Тело запроса:** отсутствует.
**Cookie:** бэк читает `refresh` из cookie (приходит автоматически, т.к. `Path=/api/auth`).

**Успех — `200 OK`:**
```
Set-Cookie: refresh=<new_or_same_token>; HttpOnly; ...   (бэк может ротировать refresh-токен)
```
```json
{ "accessToken": "eyJhbGciOi..." }
```
**Ошибки:**
- `401` `{ code: "invalid_refresh", message: "Refresh-токен невалиден" }` — фронт делает logout и редирект на `/login`.

> Важно: эндпоинт не требует заголовка `Authorization`. Если refresh cookie нет или невалиден — вернуть `401` (не `400`), чтобы фронт корректно отработал logout.

---

### 1.4. Логаут
`POST /api/auth/logout`

**Заголовок:** `Authorization: Bearer <accessToken>` (опционально, бэк может принять и без).
**Cookie:** `refresh` (если есть).

**Успех — `204 No Content`:**
Бэк инвалидирует refresh-токен в БД и шлёт:
```
Set-Cookie: refresh=; HttpOnly; SameSite=Strict; Path=/api/auth; Max-Age=0
```
Фронт удаляет `accessToken` из `localStorage` и чистит стор.

---

### 1.5. Текущий пользователь
`GET /api/auth/me`

**Заголовок:** `Authorization: Bearer <accessToken>`.

**Успех — `200 OK`:**
```json
{ "id": "uuid", "email": "user@example.com", "displayName": "user" }
```
**Ошибки:** `401` (невалидный/просроченный access — фронт попробует refresh и повторит).

---

## 2. Темы (`/api/topics`)

Все эндпоинты этого раздела требуют `Authorization: Bearer <accessToken>`, если не указано иное.

### 2.1. Список тем
`GET /api/topics`

Возвращает все темы, видимые текущему пользователю: фиксированные (системные) + пользовательские теги текущего юзера. Каждая тема содержит флаг `subscribed` — подписан ли **текущий юзер** на неё.

**Успех — `200 OK`:**
```json
[
  {
    "id": "uuid",
    "name": "Технологии",
    "slug": "tehnologii",
    "kind": "fixed",
    "subscribed": true
  },
  {
    "id": "uuid",
    "name": "Космос",
    "slug": "kosmos",
    "kind": "fixed",
    "subscribed": false
  },
  {
    "id": "uuid",
    "name": "мой-тег",
    "slug": "moj-teg",
    "kind": "user",
    "subscribed": true,
    "ownerId": "uuid"
  }
]
```
**Поля:**
- `kind` — `"fixed"` (системная, создана админом) или `"user"` (создана юзером).
- `ownerId` — только для `kind: "user"`, id владельца (для проверки прав на удаление).
- `subscribed` — bool, статус подписки текущего юзера.

---

### 2.2. Создать пользовательский тег
`POST /api/topics`

**Тело запроса:**
```json
{ "name": "мои новости" }
```
**Валидация:**
- `name` — строка 2–40 символов, обязательно. Бэк генерирует `slug` из имени (транслитерация/kebab-case).

**Успех — `201 Created`:**
```json
{
  "id": "uuid",
  "name": "мои новости",
  "slug": "moi-novosti",
  "kind": "user",
  "subscribed": true,
  "ownerId": "uuid"
}
```
Тема сразу считается подписанной текущим юзером (`subscribed: true`).

**Ошибки:**
- `400` `{ code: "invalid_name", message: "...", fields: { name: "..." } }` — если имя невалидно.
- `409` `{ code: "duplicate", message: "Тема с таким именем уже существует" }` — если у юзера уже есть тег с таким slug.

---

### 2.3. Удалить пользовательский тег
`DELETE /api/topics/:id`

Удаляет тему с `kind: "user"`, принадлежащую текущему юзеру. Фиксированные темы (`kind: "fixed"`) удалять нельзя.

**Успех — `204 No Content`.**
**Ошибки:**
- `403` `{ code: "not_owner", message: "Нельзя удалить чужую тему" }` — если тема не принадлежит юзеру или она `fixed`.
- `404` `{ code: "not_found", message: "Тема не найдена" }`.

---

### 2.4. Подписаться на тему
`POST /api/topics/:id/subscribe`

**Успех — `200 OK`:**
```json
{ "subscribed": true }
```
**Ошибки:** `404` (тема не найдена); `401` (неавторизован).

Идемпотентен: если уже подписан — вернуть `200 { subscribed: true }` (не ошибка).

---

### 2.5. Отписаться от темы
`DELETE /api/topics/:id/subscribe`

**Успех — `200 OK`:**
```json
{ "subscribed": false }
```
Идемпотентен: если уже отписан — вернуть `200 { subscribed: false }`.

---

## 3. Новости (`/api/news`)

Все эндпоинты требуют `Authorization: Bearer <accessToken>`.

### 3.1. Лента новостей по теме (с пагинацией)
`GET /api/news?topic=:topicId&page=:page&pageSize=:size`

**Query-параметры:**
| Параметр | Тип | Обяз. | По умолч. | Описание |
|---|---|---|---|---|
| `topic` | string (UUID) | да | — | id темы, по которой грузим ленту |
| `page` | int ≥ 1 | нет | `1` | номер страницы |
| `pageSize` | int 1–50 | нет | `20` | элементов на страницу |

> Фронт использует `pageSize=20` по умолчанию. Infinite scroll просто запрашивает `page=1,2,3...` последовательно.

**Успех — `200 OK`:**
```json
{
  "items": [
    {
      "id": "uuid",
      "topicId": "uuid",
      "topic": { "id": "uuid", "name": "Технологии", "slug": "tehnologii" },
      "title": "Заголовок новости",
      "summary": "Краткое описание в 1–3 предложениях",
      "coverUrl": "https://.../cover.jpg",
      "publishedAt": "2026-07-14T09:30:00Z",
      "source": "Источник / редакция",
      "read": false
    }
  ],
  "page": 1,
  "pageSize": 20,
  "total": 137,
  "hasMore": true
}
```
**Поля элемента:**
- `coverUrl` — может быть `null` (фронт показывает placeholder).
- `read` — bool, прочитана ли **этим юзером** (бэк считает по таблице user_reads).
- `summary` — plain text, без HTML.
- `topic` — вложенный объект темы для отображения бейджа.

**Поля постраничной мета:**
- `hasMore` — bool, есть ли следующая страница (фронт опирается на это для остановки infinite scroll).
- `total` — общее количество (опционально, для UI «Показано N из M»; если считать дорого — можно опустить).

**Ошибки:**
- `400` `{ code: "missing_topic", message: "Параметр topic обязателен" }`.
- `404` `{ code: "topic_not_found" }` — если `topic` не существует.

---

### 3.2. Одна новость (детальный просмотр)
`GET /api/news/:id`

**Успех — `200 OK`:**
```json
{
  "id": "uuid",
  "topicId": "uuid",
  "topic": { "id": "uuid", "name": "Технологии", "slug": "tehnologii" },
  "title": "Заголовок новости",
  "summary": "Краткое описание",
  "body": [
    "Первый параграф текста новости.",
    "Второй параграф.",
    "Третий параграф."
  ],
  "coverUrl": "https://.../cover.jpg",
  "publishedAt": "2026-07-14T09:30:00Z",
  "source": "Источник / редакция",
  "read": false
}
```
**Поля:**
- `body` — **массив строк-параграфов**, plain text. Фронт рендерит через `v-for` и `{{ }}` (без `v-html`). Никакого HTML в теле не должно быть — это требование безопасности.
- `coverUrl` — может быть `null`.
- `read` — bool, текущий статус прочтения.

**Ошибки:**
- `404` `{ code: "not_found", message: "Новость не найдена" }` — фронт редиректит на 404-страницу.

---

### 3.3. Пометить новость прочитанной
`POST /api/news/:id/read`

**Тело запроса:** отсутствует.
**Успех — `200 OK`:**
```json
{ "read": true }
```
Идемпотентен: если уже прочитана — вернуть `200 { read: true }` (не ошибка). Это важно, т.к. фронт может вызывать этот эндпоинт при каждом долистывании до конца; бэк не должен создавать дубль в таблице user_reads.

**Ошибки:** `404` (новость не найдена); `401`.

---

### 3.4. Снять отметку «прочитано»
`DELETE /api/news/:id/read`

**Успех — `200 OK`:**
```json
{ "read": false }
```
Идемпотентен: если уже непрочитана — вернуть `200 { read: false }`.

**Ошибки:** `404`; `401`.

---

## 4. Сводная таблица эндпоинтов

| Метод | Путь | Auth | Назначение |
|---|---|---|---|
| POST | `/api/auth/register` | — | регистрация |
| POST | `/api/auth/login` | — | логин, выдаёт access + refresh cookie |
| POST | `/api/auth/refresh` | (cookie) | silent refresh access-токена |
| POST | `/api/auth/logout` | + | инвалидация refresh, чистит cookie |
| GET | `/api/auth/me` | + | текущий юзер |
| GET | `/api/topics` | + | список тем (fixed + user) с флагом подписки |
| POST | `/api/topics` | + | создать пользовательский тег |
| DELETE | `/api/topics/:id` | + | удалить свой пользовательский тег |
| POST | `/api/topics/:id/subscribe` | + | подписаться на тему |
| DELETE | `/api/topics/:id/subscribe` | + | отписаться |
| GET | `/api/news?topic=&page=&pageSize=` | + | лента по теме с пагинацией |
| GET | `/api/news/:id` | + | одна новость (детальный просмотр) |
| POST | `/api/news/:id/read` | + | пометить прочитанной |
| DELETE | `/api/news/:id/read` | + | снять отметку «прочитано» |

---

## 5. CORS / cookie-заметки для бэка

**Если бэк и фронт на одном origin (бэк раздаёт статику фронта):**
- CORS не нужен.
- refresh-кука работает same-origin: `SameSite=Strict; Path=/api/auth`.

**Если фронт на отдельном домене (Netlify/Vercel и т.п.):**
- Бэк должен отдавать заголовки:
  ```
  Access-Control-Allow-Origin: https://frontend-domain.example
  Access-Control-Allow-Credentials: true
  ```
  (`Access-Control-Allow-Origin` **не может быть `*`** при `Allow-Credentials: true` — нужен точный origin фронта.)
- refresh-кука: `SameSite=None; Secure; HttpOnly; Path=/api/auth`.
- Фронт в axios ставит `withCredentials: true`, чтобы кука ходила кросс-доменно.

**Proxy в dev:** фронт использует Vite-прокси `/api → http://localhost:<порт_бэка>`, поэтому в dev CORS-вопросов нет — всё ходит same-origin через Vite.

---

## 6. Что фронт ожидает от бэка — чек-лист

- [ ] JWT: короткий access (15–30 мин) + refresh в httpOnly cookie.
- [ ] `/api/auth/refresh` возвращает **401** (не 400) при невалидном refresh.
- [ ] `/api/topics` возвращает одним списком fixed + user-темы с `subscribed` для текущего юзера.
- [ ] `/api/news` поддерживает `topic`, `page`, `pageSize` и возвращает `hasMore`.
- [ ] `body` новости — **массив строк**, plain text, без HTML.
- [ ] `read` считается на бэке для текущего юзера; POST/DELETE `/read` идемпотентны.
- [ ] `coverUrl` может быть `null` — фронт обработает.
- [ ] Единый формат ошибок `{ error: { code, message, fields? } }`.
- [ ] Все даты в ISO 8601 UTC.
