# Дизайн фронтенда новостного веб-приложения

**Дата:** 2026-07-14
**Статус:** утверждён пользователем, готов к плану реализации
**Команда:** фронт (владелец спеки) + бэкендер (REST API, см. `docs/api-contract.md`)

## 1. Назначение продукта

Новостной сайт с персональной подборкой: пользователь выбирает темы (категории), по каждой теме видит ленту новостей, открывает и читает новости, помечает их прочитанными.

## 2. Решения по продукту (из брейншторма)

| Решение | Значение |
|---|---|
| Тип приложения | Новостной сайт: темы → лента → чтение новости |
| Авторизация | Обязательная (JWT). Сайт закрытый — незалогиненный → редирект на `/login` |
| Хранение токенов | access — `localStorage`; refresh — `httpOnly` cookie |
| Темы | Гибрид: фиксированные от бэка + пользовательские теги (CRUD юзера) |
| Навигация | Главная = список тем → страница ленты темы → детальная страница новости |
| Поиск | Отсутствует (out of scope для MVP) |
| Подгрузка ленты | Infinite scroll через IntersectionObserver |
| Карточка новости | Обложка + заголовок + краткое описание + дата + бейдж темы |
| Детальная страница | Большая обложка + заголовок + текст параграфами + источник + дата |
| Тело новости | Plain text / массив параграфов (без HTML, безопасный рендер через `{{ }}`) |
| «Прочитано» | Автопометка при долистывании до конца детальной страницы + возможность снять отметку |
| Визуальный стиль | Светлая тема по умолчанию + переключатель тёмной темы (запоминается в `localStorage`) |
| UI-инструмент | Naive UI (без собственного CSS) |

## 3. Стек технологий

| Назначение | Пакет / инструмент |
|---|---|
| Сборка / dev-сервер | Vite 5 |
| Vue-плагин Vite | `@vitejs/plugin-vue` |
| Фреймворк | Vue 3 (Composition API, `<script setup>`, SFC `.vue`) |
| Роутинг | `vue-router@4` (history mode) |
| Состояние | Pinia |
| HTTP-клиент | axios (с interceptor-ами) |
| UI-кит | Naive UI |
| Язык | JavaScript (без TypeScript; может быть введён позже) |

## 4. Архитектурный подход

**Слоистая структура** (подход A из брейншторма): директории по типу ответственности — `api/`, `stores/`, `views/`, `components/`, `composables/`, `router/`.

Обоснование: чёткие границы, низкий порог входа для новичка во фронте, достаточно для заявленных фич (auth, темы, ленты, infinite scroll, read-status, тёмная тема), масштабируется средне без оверхеда feature-based.

## 5. Структура проекта

```
untitled/
├── index.html
├── package.json
├── vite.config.js               # proxy /api → бэк; плагин vue
├── .env.development             # VITE_API_BASE=/api
├── .env.production              # VITE_API_BASE=/api (бэк раздаёт статику)
├── docs/
│   ├── api-contract.md          # REST API-контракт для тимейта
│   └── superpowers/specs/
│       └── 2026-07-14-news-frontend-design.md   # этот документ
└── src/
    ├── main.js                  # createApp + plugin-ы (router, pinia, naive)
    ├── App.vue                  # NConfigProvider (тема) + NMessageProvider + NDialogProvider + AppLayout
    ├── api/
    │   ├── http.js              # axios instance, baseURL, interceptors (access / 401 → refresh)
    │   ├── auth.js              # login, register, refresh, me, logout
    │   ├── topics.js            # list, create, delete, subscribe, unsubscribe
    │   └── news.js              # list (paged), get one, markRead, unmarkRead
    ├── stores/
    │   ├── auth.js              # user, accessToken, status; login/register/logout/refresh
    │   ├── topics.js            # fixedTopics, userTopics; load/subscribe/unsubscribe/createCustom/delete
    │   └── news.js              # feedsByTopic (Map), readIds (Set); loadFeed/loadNews/toggleRead
    ├── router/
    │   └── index.js             # маршруты + beforeEach guard
    ├── views/
    │   ├── LoginView.vue
    │   ├── RegisterView.vue
    │   ├── TopicsView.vue           # главная: список тем (fixed + user), подписки
    │   ├── FeedView.vue             # лента темы, infinite scroll
    │   ├── NewsItemView.vue         # детальный просмотр + автопометка read
    │   └── NotFoundView.vue
    ├── components/
    │   ├── AppLayout.vue            # шапка + <router-view> + футер
    │   ├── AppHeader.vue            # логотип, тумблер темы, аватар/логаут
    │   ├── ThemeToggle.vue          # NSwitch + localStorage
    │   ├── TopicCard.vue            # карточка темы на главной
    │   ├── TopicChip.vue            # тег/чип темы
    │   ├── NewsCard.vue             # карточка новости (обложка+заголовок+summary+дата+бейдж)
    │   ├── ReadBadge.vue            # бейдж «прочитано»
    │   └── InfiniteScrollSentinel.vue   # sentinel + emits 'reach-bottom'
    ├── composables/
    │   ├── useTheme.js              # 'light'|'dark' + persist localStorage
    │   ├── useInfiniteScroll.js     # обёртка над IntersectionObserver
    │   └── useReadStatus.js         # markOnReachBottom(newsId) + toggle(newsId)
    └── assets/
        └── logo.svg
```

## 6. Роутинг и навигация

| Path | Name | View | Guard |
|---|---|---|---|
| `/login` | login | LoginView | только для гостей (редирект на `/` если залогинен) |
| `/register` | register | RegisterView | только для гостей |
| `/` | topics | TopicsView | требует auth |
| `/topics/:topicId` | feed | FeedView | требует auth |
| `/news/:newsId` | news | NewsItemView | требует auth |
| `/:pathMatch(.*)*` | not-found | NotFoundView | — |

**Navigation guard:** `router.beforeEach` проверяет `authStore.accessToken`. Если токена нет и роут требует auth → редирект на `/login?redirect=<исходный path>`. После успешного login — редирект на `redirect` или `/`.

## 7. Поток данных

### 7.1 Авторизация
1. `LoginView` → `authStore.login(email, password)` → `api/auth.js.login` → `POST /api/auth/login`.
2. Бэк возвращает `{ accessToken }` в теле и `Set-Cookie: refresh=...; HttpOnly; SameSite=Strict; Path=/api/auth`.
3. `authStore` сохраняет `accessToken` в `localStorage` и `user` в памяти.
4. `axios` request interceptor добавляет `Authorization: Bearer <accessToken>` ко всем запросам `/api/*`.
5. При 401 response interceptor запускает silent refresh: `POST /api/auth/refresh` (refresh-токен автоматически в cookie), получает новый `accessToken`, повторяет исходный запрос. Если refresh тоже 401 → `authStore.logout()` + редирект `/login`.

### 7.2 Темы
1. При заходе на `/` `TopicsView` → `topicsStore.load()` → `api/topics.list()` → `GET /api/topics`.
2. Стор хранит `fixedTopics` (kind='fixed') и `userTopics` (kind='user').
3. Подписка: клик по TopicCard → `topicsStore.subscribe(topicId)` → `POST /api/topics/:id/subscribe`, локально обновляет `subscribed: true`.
4. Создание пользовательского тега: форма → `topicsStore.createCustom(name)` → `POST /api/topics { name }`, добавляет в `userTopics`.
5. Удаление своего тега: `topicsStore.deleteCustom(id)` → `DELETE /api/topics/:id`.

### 7.3 Лента новостей (infinite scroll)
1. `FeedView` на `:topicId` → `newsStore.loadFeed(topicId, page=1)` → `api/news.list({ topic: topicId, page: 1, pageSize: 20 })`.
2. Стор хранит `feedsByTopic: Map<topicId, { items, page, hasMore, loading }>`.
3. `InfiniteScrollSentinel` (через `useInfiniteScroll`) при попадании во viewport emits `reach-bottom`.
4. `FeedView` реагирует: если `hasMore && !loading` → `newsStore.loadFeed(topicId, page+1)`, аппендит `items`.
5. Состояния: `loading` (NSpin/skeleton), `error` (NEmpty + кнопка повтора), конец ленты (`hasMore=false` → текст «Больше нет»).

### 7.4 Детальная страница и «прочитано»
1. `NewsItemView` на `:newsId` → `newsStore.loadNews(newsId)` → `api/news.get(newsId)` → `GET /api/news/:id`.
2. Рендер: большая обложка, заголовок, дата, источник, бейдж темы (TopicChip), параграфы через `v-for` и `{{ }}` (без `v-html`).
3. Внизу страницы — `InfiniteScrollSentinel` (или просто sentinel-`<div>`). При попадании в viewport → `useReadStatus.markOnReachBottom(newsId)` → `POST /api/news/:id/read`, стор обновляет `readIds` и `news.read=true`, показывается ReadBadge.
4. Кнопка «Снять отметку» в ReadBadge → `useReadStatus.toggle(newsId)` → если был `read=true` → `DELETE /api/news/:id/read`, `read=false`.
5. Дублирование запросов `markRead` защищено флагом «уже отмечено» в сторе, чтобы не слать POST при каждом срабатывании sentinel.

## 8. Состояние (Pinia сторы)

### `auth.js`
- **state:** `user: Object|null`, `accessToken: string|null`, `status: 'idle'|'loading'|'error'`
- **getters:** `isAuthenticated`
- **actions:** `login(email, password)`, `register(email, password)`, `refresh()`, `logout()`, `fetchMe()`
- access-токен persists в `localStorage` (ключ `news_access_token`); при инициализации стор читает его.

### `topics.js`
- **state:** `fixedTopics: Topic[]`, `userTopics: Topic[]`, `status`
- **getters:** `allTopics`, `subscribedTopics` (фильтр `subscribed === true`)
- **actions:** `load()`, `subscribe(topicId)`, `unsubscribe(topicId)`, `createCustom(name)`, `deleteCustom(id)`

### `news.js`
- **state:** `feedsByTopic: Map<topicId, FeedState>`, `currentNews: News|null`, `readIds: Set<newsId>` (кэш для ленты, чтобы не тянуть из бэка)
- **FeedState:** `{ items: News[], page: number, pageSize: number, hasMore: boolean, loading: boolean, error: boolean }`
- **actions:** `loadFeed(topicId, page?)`, `loadNews(newsId)`, `markRead(newsId)`, `unmarkRead(newsId)`, `toggleRead(newsId)`

## 9. Обработка ошибок

| Сценарий | Поведение |
|---|---|
| Сетевая ошибка / 5xx | `NMessage` типа error: «Не удалось связаться с сервером». В ленте — NEmpty + кнопка повтора. |
| 401 на обычном запросе | response interceptor → silent refresh; успех → повтор запроса; провал → logout + редирект `/login` |
| 401 на `/auth/refresh` | logout + редирект `/login` (без message) |
| 400 на login/register | Показать field-ошибки под инпутами (Naive UI form validation) |
| 404 на `/news/:id` | Redirect на NotFoundView |
| 403 на удалении чужого тега | `NMessage` error: «Нельзя удалить чужую тему» |

## 10. Темы оформления (light/dark)

- `useTheme` composable: `theme = ref<'light'|'dark'>`, читает `localStorage['news_theme']` (дефолт `'light'`), при изменении persist-ит обратно.
- `App.vue` оборачивает приложение в `NConfigProvider :theme="theme === 'dark' ? darkTheme : null"`.
- `ThemeToggle` — `NSwitch` с иконками солнце/луна, биндится на `useTheme`.

## 11. Vite proxy и интеграция с бэком

```js
// vite.config.js
server: {
  proxy: {
    '/api': 'http://localhost:3000'   // адрес бэкендера
  }
}
```

Во фронте все запросы идут на `/api/...` (`VITE_API_BASE=/api`). В dev Vite проксирует на бэк — ноль проблем с CORS. Refresh-кука с `Path=/api/auth` ходит через proxy корректно.

## 12. Деплой / merge с бэком

Рекомендуемый вариант (простой): фронт собирается в `dist/` (`npm run build`), бэк раздаёт `dist/` как статику и отвечает на `/api/*` в одном процессе. CORS не нужен, refresh-кука работает same-origin.

Альтернатива (если деплой раздельный): фронт на статик-хостинге (Netlify/Vercel), бэк отдельно, на бэке разрешён CORS с `credentials: 'include'`, refresh-кука с `SameSite=None; Secure`.

Финальное решение остаётся за командой; спека не фиксирует конкретный режим деплоя.

## 13. Что НЕ входит в MVP (out of scope)

- Поиск по новостям.
- Рекомендательная лента / алгоритмическая сортировка.
- Комментарии, лайки, шеры.
- Push-уведомления.
- Мультиязычность.
- SSR / SEO-оптимизация.
- TypeScript (может быть введён позже).
- Тесты (вынести в отдельный план после стабилизации API-контракта).

## 14. Критерии успеха MVP

1. Пользователь может зарегистрироваться и залогиниться.
2. На главной виден список фиксированных тем и может создать свой тег.
3. Подписка/отписка от тем работает и сохраняется между сессиями.
4. По подписанной теме открывается лента с infinite scroll.
5. Новость открывается на детальной странице с обложкой и текстом.
6. При долистывании до конца новость помечается прочитанной; отметку можно снять.
7. Переключатель тёмной/светлой темы работает и запоминается.
8. При истечении access-токена silent refresh отрабатывает безvisible-сбоев.
9. Сборка `npm run build` produces валидную статику в `dist/`.
