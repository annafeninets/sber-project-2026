# News Frontend Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Построить фронтенд новостного веб-приложения на Vite + Vue 3 с авторизацией JWT, темами, лентами новостей с infinite scroll и автопометкой «прочитано».

**Architecture:** Слоистая структура (api/stores/views/components/composables/router). Pinia для состояния, axios с interceptor-ами для JWT + silent refresh, vue-router с auth-guard, Naive UI как UI-кит со встроенной тёмной темой. В dev запросы `/api` проксируются Vite на бэк.

**Tech Stack:** Vite 5, Vue 3 (`<script setup>`), vue-router 4, Pinia 2, axios, Naive UI, JavaScript (без TS).

## Global Constraints

- Node.js ≥ 18 (требование Vite 5).
- Пакеты ставятся через `npm`.
- Базовый URL API: `/api` (через Vite proxy в dev, same-origin в prod).
- access-токен хранится в `localStorage` под ключом `news_access_token`.
- refresh-токен — только в httpOnly cookie (`Path=/api/auth`), фронт его не читает.
- Тело новости — массив строк-параграфов (plain text), рендер только через `{{ }}` (без `v-html`).
- UI — только Naive UI, собственный CSS не пишем (кроме редких точечных стилей через `<style scoped>` если абсолютно необходимо).
- Тесты автопроверкой не покрываются (out of scope MVP по спеке); верификация — ручная через dev-сервер.
- Коммиты — частые, после каждой задачи; сообщения в стиле `feat:`, `chore:`, `fix:` на английске.

---

## File Structure

| Файл | Ответственность |
|---|---|
| `package.json` | зависимости, скрипты `dev`/`build`/`preview` |
| `vite.config.js` | плагин Vue, proxy `/api` → бэк |
| `.env.development` | `VITE_API_BASE=/api` |
| `.env.production` | `VITE_API_BASE=/api` |
| `index.html` | точка входа Vite, монтирование `#app` |
| `src/main.js` | createApp, подключение router/pinia/naive |
| `src/App.vue` | NConfigProvider + провайдеры Naive + AppLayout |
| `src/router/index.js` | маршруты + beforeEach guard |
| `src/api/http.js` | axios instance, interceptors (access, 401→refresh) |
| `src/api/auth.js` | register, login, refresh, logout, me |
| `src/api/topics.js` | list, create, delete, subscribe, unsubscribe |
| `src/api/news.js` | list (paged), get, markRead, unmarkRead |
| `src/stores/auth.js` | Pinia: user, accessToken, login/register/refresh/logout/fetchMe |
| `src/stores/topics.js` | Pinia: fixedTopics, userTopics, load/subscribe/create/delete |
| `src/stores/news.js` | Pinia: feedsByTopic Map, currentNews, loadFeed/loadNews/toggleRead |
| `src/views/LoginView.vue` | форма логина |
| `src/views/RegisterView.vue` | форма регистрации |
| `src/views/TopicsView.vue` | главная: список тем + создание тега |
| `src/views/FeedView.vue` | лента темы + infinite scroll |
| `src/views/NewsItemView.vue` | детальная страница + автопометка |
| `src/views/NotFoundView.vue` | 404 |
| `src/components/AppLayout.vue` | шапка + router-view + футер |
| `src/components/AppHeader.vue` | лого, ThemeToggle, аватар/логаут |
| `src/components/ThemeToggle.vue` | NSwitch светлой/тёмной темы |
| `src/components/TopicCard.vue` | карточка темы |
| `src/components/TopicChip.vue` | бейдж темы |
| `src/components/NewsCard.vue` | карточка новости |
| `src/components/ReadBadge.vue` | бейдж «прочитано» |
| `src/components/InfiniteScrollSentinel.vue` | sentinel + emit `reach-bottom` |
| `src/composables/useTheme.js` | тема + localStorage |
| `src/composables/useInfiniteScroll.js` | IntersectionObserver обёртка |
| `src/composables/useReadStatus.js` | markOnReachBottom + toggle |
| `src/assets/logo.svg` | логотип-заглушка |

---

## Task 1: Scaffold Vite + Vue project

**Files:**
- Modify: `package.json`, `vite.config.js`, `index.html`
- Create: `.env.development`, `.env.production`, `src/main.js`, `src/App.vue`

**Interfaces:**
- Produces: рабочее Vue-приложение, запускаемое `npm run dev`, с пустой `App.vue`.

- [ ] **Step 1: Установить Vite + Vue плагин и создать структуру**

Удали старые файлы-заглушки и поставь зависимости. В корне проекта:

```bash
npm install --save-dev vite @vitejs/plugin-vue
npm install vue vue-router@4 pinia axios naive-ui
```

- [ ] **Step 2: Обновить `package.json` скрипты**

```json
{
  "name": "untitled",
  "version": "1.0.0",
  "private": true,
  "type": "module",
  "scripts": {
    "dev": "vite",
    "build": "vite build",
    "preview": "vite preview"
  }
}
```

Удали поле `"main": "index.js"`. Поле `"type": "module"` обязательно (Vite использует ESM).

- [ ] **Step 3: Создать `vite.config.js`**

```js
import { defineConfig } from 'vite'
import vue from '@vitejs/plugin-vue'

export default defineConfig({
  plugins: [vue()],
  server: {
    proxy: {
      '/api': {
        target: 'http://localhost:3000',
        changeOrigin: true,
      },
    },
  },
})
```

`target` — адрес бэкендера; уточни у тимейта порт и поправь при необходимости.

- [ ] **Step 4: Создать `.env.development` и `.env.production`**

`.env.development`:
```
VITE_API_BASE=/api
```
`.env.production`:
```
VITE_API_BASE=/api
```

- [ ] **Step 5: Создать `index.html` в корне**

```html
<!DOCTYPE html>
<html lang="ru">
  <head>
    <meta charset="UTF-8" />
    <link rel="icon" type="image/svg+xml" href="/src/assets/logo.svg" />
    <meta name="viewport" content="width=device-width, initial-scale=1.0" />
    <title>Новости</title>
  </head>
  <body>
    <div id="app"></div>
    <script type="module" src="/src/main.js"></script>
  </body>
</html>
```

- [ ] **Step 6: Удалить старый `index.js`**

```bash
git rm index.js
```

- [ ] **Step 7: Создать `src/assets/logo.svg` (заглушка)**

```svg
<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 32 32"><rect width="32" height="32" rx="6" fill="#18a058"/><text x="16" y="22" font-size="18" text-anchor="middle" fill="#fff" font-family="sans-serif">N</text></svg>
```

- [ ] **Step 8: Создать `src/App.vue` (минимальная заглушка)**

```vue
<script setup>
</script>

<template>
  <div style="padding: 24px; font-family: sans-serif">
    <h1>Новости</h1>
    <p>Скелет приложения запущен.</p>
  </div>
</template>
```

- [ ] **Step 9: Создать `src/main.js`**

```js
import { createApp } from 'vue'
import App from './App.vue'

createApp(App).mount('#app')
```

- [ ] **Step 10: Проверить запуск dev-сервера**

Run: `npm run dev`
Expected: Vite стартует на `http://localhost:5173`, в браузере открывается страница с «Новости / Скелет приложения запущен.». Ошибок в консоли нет.

- [ ] **Step 11: Commit**

```bash
git add -A
git commit -m "chore: scaffold Vite + Vue project"
```

---

## Task 2: Naive UI providers + theme composable + ThemeToggle

**Files:**
- Create: `src/composables/useTheme.js`, `src/components/ThemeToggle.vue`, `src/components/AppLayout.vue`, `src/components/AppHeader.vue`
- Modify: `src/App.vue`, `src/main.js`

**Interfaces:**
- Consumes: naive-ui (`NConfigProvider`, `darkTheme`, `NSwitch`, `NLayout`, `NLayoutHeader`, `NLayoutContent`)
- Produces:
  - `useTheme()` → `{ theme: Ref<'light'|'dark'>, toggle: () => void }`
  - `ThemeToggle` компонент
  - `AppLayout` со слотом default
  - `AppHeader` со слотом для навигации (пока пусто)

- [ ] **Step 1: Создать `src/composables/useTheme.js`**

```js
import { ref, watch } from 'vue'

const STORAGE_KEY = 'news_theme'
const theme = ref(localStorage.getItem(STORAGE_KEY) === 'dark' ? 'dark' : 'light')

watch(theme, (value) => {
  localStorage.setItem(STORAGE_KEY, value)
})

export function useTheme() {
  const toggle = () => {
    theme.value = theme.value === 'light' ? 'dark' : 'light'
  }
  return { theme, toggle }
}
```

Singleton-`ref` на уровне модуля — тема одна на всё приложение.

- [ ] **Step 2: Создать `src/components/ThemeToggle.vue`**

```vue
<script setup>
import { NSwitch } from 'naive-ui'
import { useTheme } from '../composables/useTheme'

const { theme, toggle } = useTheme()
</script>

<template>
  <NSwitch
    :value="theme === 'dark'"
    @update:value="toggle"
    size="large"
  >
    <template #checked>🌙</template>
    <template #unchecked>☀️</template>
  </NSwitch>
</template>
```

- [ ] **Step 3: Создать `src/components/AppHeader.vue`**

```vue
<script setup>
import { NLayoutHeader, NSpace } from 'naive-ui'
import ThemeToggle from './ThemeToggle.vue'
</script>

<template>
  <NLayoutHeader bordered style="height: 64px; display: flex; align-items: center; padding: 0 24px;">
    <NSpace align="center" justify="space-between" style="width: 100%;">
      <RouterLink to="/" style="font-weight: 700; font-size: 20px; color: inherit; text-decoration: none;">
        Новости
      </RouterLink>
      <NSpace align="center">
        <ThemeToggle />
      </NSpace>
    </NSpace>
  </NLayoutHeader>
</template>
```

- [ ] **Step 4: Создать `src/components/AppLayout.vue`**

```vue
<script setup>
import { NLayout, NLayoutContent } from 'naive-ui'
import AppHeader from './AppHeader.vue'
</script>

<template>
  <NLayout position="absolute">
    <AppHeader />
    <NLayoutContent style="padding: 24px;">
      <slot />
    </NLayoutContent>
  </NLayout>
</template>
```

- [ ] **Step 5: Обновить `src/App.vue` — провайдеры Naive + тема**

```vue
<script setup>
import { computed } from 'vue'
import { NConfigProvider, NMessageProvider, NDialogProvider, NNotificationProvider, darkTheme, GlobalThemeOverrides } from 'naive-ui'
import AppLayout from './components/AppLayout.vue'
import { useTheme } from './composables/useTheme'

const { theme } = useTheme()
const naiveTheme = computed(() => (theme.value === 'dark' ? darkTheme : null))
</script>

<template>
  <NConfigProvider :theme="naiveTheme">
    <NMessageProvider>
      <NDialogProvider>
        <NNotificationProvider>
          <AppLayout>
            <p>Контент появится здесь.</p>
          </AppLayout>
        </NNotificationProvider>
      </NDialogProvider>
    </NMessageProvider>
  </NConfigProvider>
</template>
```

- [ ] **Step 6: Проверить в браузере**

Run: `npm run dev`
Expected: страница с шапкой «Новости» и переключателем ☀️/🌙. Клик по переключателю меняет тему (фон становится тёмным). После перезагрузки тема сохраняется.

- [ ] **Step 7: Commit**

```bash
git add -A
git commit -m "feat: setup Naive UI providers and theme toggle"
```

---

## Task 3: axios http layer с JWT interceptors

**Files:**
- Create: `src/api/http.js`

**Interfaces:**
- Produces:
  - `http` — axios instance с `baseURL = import.meta.env.VITE_API_BASE`, `withCredentials: true`, request interceptor добавляет `Authorization: Bearer <accessToken>`, response interceptor на 401 запускает silent refresh через `POST /api/auth/refresh` и ретраит исходный запрос; при провале refresh — вызывает зарегистрированный `onAuthFailure` callback (стором auth).

- [ ] **Step 1: Создать `src/api/http.js`**

```js
import axios from 'axios'

const ACCESS_KEY = 'news_access_token'

export const http = axios.create({
  baseURL: import.meta.env.VITE_API_BASE,
  withCredentials: true,
  timeout: 15000,
})

let onAuthFailure = () => {}
export function setAuthFailureHandler(fn) {
  onAuthFailure = fn
}

// Request interceptor: добавляем access-токен
http.interceptors.request.use((config) => {
  const token = localStorage.getItem(ACCESS_KEY)
  if (token && !config.url?.includes('/auth/refresh')) {
    config.headers.Authorization = `Bearer ${token}`
  }
  return config
})

// Response interceptor: silent refresh на 401
let isRefreshing = false
let queue = []

http.interceptors.response.use(
  (response) => response,
  async (error) => {
    const originalRequest = error.config
    const status = error.response?.status

    if (status !== 401 || originalRequest._retry || originalRequest.url?.includes('/auth/refresh')) {
      return Promise.reject(error)
    }

    if (isRefreshing) {
      return new Promise((resolve, reject) => {
        queue.push({ resolve, reject, originalRequest })
      })
    }

    originalRequest._retry = true
    isRefreshing = true

    try {
      const res = await axios.post(
        `${import.meta.env.VITE_API_BASE}/auth/refresh`,
        null,
        { withCredentials: true }
      )
      const newToken = res.data.accessToken
      localStorage.setItem(ACCESS_KEY, newToken)
      queue.forEach(({ resolve, originalRequest: req }) => {
        req.headers.Authorization = `Bearer ${newToken}`
        resolve(http(req))
      })
      queue = []
      originalRequest.headers.Authorization = `Bearer ${newToken}`
      return http(originalRequest)
    } catch (refreshError) {
      queue.forEach(({ reject }) => reject(refreshError))
      queue = []
      onAuthFailure()
      return Promise.reject(refreshError)
    } finally {
      isRefreshing = false
    }
  }
)
```

Замечания: refresh-запрос идёт через отдельный axios instance (без interceptors), чтобы избежать рекурсии. Очередь `queue` накапливает параллельные запросы, упавшие с 401, пока идёт refresh.

- [ ] **Step 2: Проверить, что модуль импортируется без ошибок**

Создай временно в `src/main.js` импорт и удали сразу после проверки:

```js
import './api/http.js'
```

Run: `npm run dev`
Expected: страница грузится без ошибок в консоли. Удали временный импорт после проверки.

- [ ] **Step 3: Commit**

```bash
git add -A
git commit -m "feat: setup axios http layer with JWT interceptors"
```

---

## Task 4: Auth API layer

**Files:**
- Create: `src/api/auth.js`

**Interfaces:**
- Consumes: `http` from `src/api/http.js`
- Produces:
  - `register({ email, password })` → `POST /auth/register` → `{ id, email }`
  - `login({ email, password })` → `POST /auth/login` → `{ accessToken }` (+refresh cookie)
  - `refresh()` → `POST /auth/refresh` → `{ accessToken }`
  - `logout()` → `POST /auth/logout`
  - `me()` → `GET /auth/me` → `{ id, email, displayName }`

- [ ] **Step 1: Создать `src/api/auth.js`**

```js
import { http } from './http'

export function register(payload) {
  return http.post('/auth/register', payload).then((r) => r.data)
}

export function login(payload) {
  return http.post('/auth/login', payload).then((r) => r.data)
}

export function refresh() {
  return http.post('/auth/refresh').then((r) => r.data)
}

export function logout() {
  return http.post('/auth/logout').then((r) => r.data)
}

export function me() {
  return http.get('/auth/me').then((r) => r.data)
}
```

- [ ] **Step 2: Commit**

```bash
git add -A
git commit -m "feat: add auth API layer"
```

---

## Task 5: Pinia auth store

**Files:**
- Create: `src/stores/auth.js`
- Modify: `src/main.js` (подключить Pinia), `src/api/http.js` (зарегистрировать onAuthFailure)

**Interfaces:**
- Produces:
  - `useAuthStore()` → Pinia store:
    - state: `user: null`, `accessToken: null|string`, `status: 'idle'|'loading'|'error'`
    - getters: `isAuthenticated`
    - actions: `init()` (читает токен из localStorage), `login(email, password)`, `register(email, password)`, `doRefresh()`, `fetchMe()`, `logout()`

- [ ] **Step 1: Создать `src/stores/auth.js`**

```js
import { defineStore } from 'pinia'
import * as authApi from '../api/auth'

const ACCESS_KEY = 'news_access_token'

export const useAuthStore = defineStore('auth', {
  state: () => ({
    user: null,
    accessToken: localStorage.getItem(ACCESS_KEY) || null,
    status: 'idle',
  }),
  getters: {
    isAuthenticated: (state) => !!state.accessToken,
  },
  actions: {
    init() {
      if (this.accessToken) {
        this.fetchMe().catch(() => {
          this.logout()
        })
      }
    },
    async login(email, password) {
      this.status = 'loading'
      try {
        const { accessToken } = await authApi.login({ email, password })
        this.accessToken = accessToken
        localStorage.setItem(ACCESS_KEY, accessToken)
        await this.fetchMe()
        this.status = 'idle'
      } catch (e) {
        this.status = 'error'
        throw e
      }
    },
    async register(email, password) {
      this.status = 'loading'
      try {
        await authApi.register({ email, password })
        await this.login(email, password)
        this.status = 'idle'
      } catch (e) {
        this.status = 'error'
        throw e
      }
    },
    async fetchMe() {
      const user = await authApi.me()
      this.user = user
      return user
    },
    async doRefresh() {
      const { accessToken } = await authApi.refresh()
      this.accessToken = accessToken
      localStorage.setItem(ACCESS_KEY, accessToken)
      return accessToken
    },
    async logout() {
      try {
        await authApi.logout()
      } catch (_) {}
      this.user = null
      this.accessToken = null
      localStorage.removeItem(ACCESS_KEY)
    },
  },
})
```

- [ ] **Step 2: Подключить Pinia в `src/main.js`**

```js
import { createApp } from 'vue'
import { createPinia } from 'pinia'
import App from './App.vue'

const app = createApp(App)
app.use(createPinia())
app.mount('#app')
```

- [ ] **Step 3: Зарегистрировать onAuthFailure в `src/api/http.js`**

В `src/main.js` после создания pinia добавь:

```js
import { setAuthFailureHandler } from './api/http'
import { useAuthStore } from './stores/auth'

setAuthFailureHandler(() => {
  const auth = useAuthStore()
  auth.logout()
  window.location.href = '/login'
})
```

Итоговый `src/main.js`:

```js
import { createApp } from 'vue'
import { createPinia } from 'pinia'
import App from './App.vue'
import { setAuthFailureHandler } from './api/http'
import { useAuthStore } from './stores/auth'

const app = createApp(App)
const pinia = createPinia()
app.use(pinia)

setAuthFailureHandler(() => {
  const auth = useAuthStore()
  auth.logout()
  window.location.href = '/login'
})

app.mount('#app')
```

- [ ] **Step 4: Проверить запуск без ошибок**

Run: `npm run dev`
Expected: страница грузится, в консоли нет ошибок импорта. (Бэк недоступен — `init()` тихо упадёт и сделает logout, это нормально.)

- [ ] **Step 5: Commit**

```bash
git add -A
git commit -m "feat: add Pinia auth store and wire failure handler"
```

---

## Task 6: Router + auth guard + Login/Register views

**Files:**
- Create: `src/router/index.js`, `src/views/LoginView.vue`, `src/views/RegisterView.vue`, `src/views/NotFoundView.vue`, `src/views/TopicsView.vue` (заглушка)
- Modify: `src/main.js` (router), `src/App.vue` (router-view), `src/stores/auth.js` (вызывать `init()`)

**Interfaces:**
- Produces:
  - `router` с маршрутами `/login`, `/register`, `/`, `/:pathMatch(.*)*`
  - navigation guard: требует auth для `/`, редиректит на `/login?redirect=...`; гость на `/login`/`/register` при наличии токена → `/`

- [ ] **Step 1: Создать `src/views/LoginView.vue`**

```vue
<script setup>
import { ref } from 'vue'
import { useRouter, useRoute } from 'vue-router'
import { NCard, NForm, NFormItem, NInput, NButton, NSpace, useMessage } from 'naive-ui'
import { useAuthStore } from '../stores/auth'

const router = useRouter()
const route = useRoute()
const message = useMessage()
const auth = useAuthStore()

const form = ref({ email: '', password: '' })
const loading = ref(false)

async function handleSubmit() {
  loading.value = true
  try {
    await auth.login(form.value.email, form.value.password)
    message.success('Вход выполнен')
    const redirect = route.query.redirect || '/'
    router.replace(redirect)
  } catch (e) {
    const msg = e.response?.data?.error?.message || 'Неверный email или пароль'
    message.error(msg)
  } finally {
    loading.value = false
  }
}
</script>

<template>
  <div style="max-width: 420px; margin: 64px auto;">
    <NCard title="Вход">
      <NForm @submit.prevent="handleSubmit">
        <NFormItem label="Email">
          <NInput v-model:value="form.email" type="text" placeholder="you@example.com" />
        </NFormItem>
        <NFormItem label="Пароль">
          <NInput v-model:value="form.password" type="password" show-password-on="click" />
        </NFormItem>
        <NSpace vertical>
          <NButton type="primary" block :loading="loading" @click="handleSubmit">Войти</NButton>
          <NButton text @click="router.push('/register')">Нет аккаунта? Зарегистрироваться</NButton>
        </NSpace>
      </NForm>
    </NCard>
  </div>
</template>
```

- [ ] **Step 2: Создать `src/views/RegisterView.vue`**

```vue
<script setup>
import { ref } from 'vue'
import { useRouter } from 'vue-router'
import { NCard, NForm, NFormItem, NInput, NButton, NSpace, useMessage } from 'naive-ui'
import { useAuthStore } from '../stores/auth'

const router = useRouter()
const message = useMessage()
const auth = useAuthStore()

const form = ref({ email: '', password: '' })
const loading = ref(false)

async function handleSubmit() {
  if (form.value.password.length < 8) {
    message.error('Пароль минимум 8 символов')
    return
  }
  loading.value = true
  try {
    await auth.register(form.value.email, form.value.password)
    message.success('Регистрация успешна')
    router.replace('/')
  } catch (e) {
    const msg = e.response?.data?.error?.message || 'Ошибка регистрации'
    message.error(msg)
  } finally {
    loading.value = false
  }
}
</script>

<template>
  <div style="max-width: 420px; margin: 64px auto;">
    <NCard title="Регистрация">
      <NForm @submit.prevent="handleSubmit">
        <NFormItem label="Email">
          <NInput v-model:value="form.email" type="text" placeholder="you@example.com" />
        </NFormItem>
        <NFormItem label="Пароль">
          <NInput v-model:value="form.password" type="password" show-password-on="click" placeholder="минимум 8 символов" />
        </NFormItem>
        <NSpace vertical>
          <NButton type="primary" block :loading="loading" @click="handleSubmit">Зарегистрироваться</NButton>
          <NButton text @click="router.push('/login')">Уже есть аккаунт? Войти</NButton>
        </NSpace>
      </NForm>
    </NCard>
  </div>
</template>
```

- [ ] **Step 3: Создать `src/views/TopicsView.vue` (заглушка, заполним в Task 9)**

```vue
<script setup>
</script>

<template>
  <div>
    <h2>Главная (список тем)</h2>
    <p>Появится в Task 9.</p>
  </div>
</template>
```

- [ ] **Step 4: Создать `src/views/NotFoundView.vue`**

```vue
<script setup>
import { useRouter } from 'vue-router'
import { NButton, NResult } from 'naive-ui'
const router = useRouter()
</script>

<template>
  <NResult status="404" title="404" description="Страница не найдена">
    <template #footer>
      <NButton type="primary" @click="router.replace('/')">На главную</NButton>
    </template>
  </NResult>
</template>
```

- [ ] **Step 5: Создать `src/router/index.js`**

```js
import { createRouter, createWebHistory } from 'vue-router'
import { useAuthStore } from '../stores/auth'

const routes = [
  { path: '/login', name: 'login', component: () => import('../views/LoginView.vue'), meta: { guest: true } },
  { path: '/register', name: 'register', component: () => import('../views/RegisterView.vue'), meta: { guest: true } },
  { path: '/', name: 'topics', component: () => import('../views/TopicsView.vue'), meta: { auth: true } },
  { path: '/:pathMatch(.*)*', name: 'not-found', component: () => import('../views/NotFoundView.vue') },
]

const router = createRouter({
  history: createWebHistory(),
  routes,
})

router.beforeEach((to) => {
  const auth = useAuthStore()
  if (to.meta.auth && !auth.isAuthenticated) {
    return { name: 'login', query: { redirect: to.fullPath } }
  }
  if (to.meta.guest && auth.isAuthenticated) {
    return { name: 'topics' }
  }
})

export default router
```

- [ ] **Step 6: Подключить router в `src/main.js`**

Добавь импорт и `app.use(router)`:

```js
import router from './router'
// ...
app.use(router)
app.mount('#app')
```

Полный `src/main.js`:

```js
import { createApp } from 'vue'
import { createPinia } from 'pinia'
import App from './App.vue'
import router from './router'
import { setAuthFailureHandler } from './api/http'
import { useAuthStore } from './stores/auth'

const app = createApp(App)
const pinia = createPinia()
app.use(pinia)
app.use(router)

setAuthFailureHandler(() => {
  const auth = useAuthStore()
  auth.logout()
  window.location.href = '/login'
})

app.mount('#app')
```

- [ ] **Step 7: Заменить контент в `src/App.vue` на `<RouterView>`**

```vue
<script setup>
import { computed, onMounted } from 'vue'
import { NConfigProvider, NMessageProvider, NDialogProvider, NNotificationProvider, darkTheme } from 'naive-ui'
import { useAuthStore } from './stores/auth'
import { useTheme } from './composables/useTheme'

const { theme } = useTheme()
const naiveTheme = computed(() => (theme.value === 'dark' ? darkTheme : null))
const auth = useAuthStore()

onMounted(() => auth.init())
</script>

<template>
  <NConfigProvider :theme="naiveTheme">
    <NMessageProvider>
      <NDialogProvider>
        <NNotificationProvider>
          <RouterView />
        </NNotificationProvider>
      </NDialogProvider>
    </NMessageProvider>
  </NConfigProvider>
</template>
```

Внимание: `<RouterView>` доступен глобально через `vue-router` при `app.use(router)`. Login/Register рендерятся **без** AppLayout (чистая страница), а защищённые роуты оборачивают свой контент в `AppLayout` сами — так логин-экран не имеет шапки.

- [ ] **Step 8: Проверить навигацию**

Run: `npm run dev`
Expected:
- При открытии `/` — редирект на `/login?redirect=/` (т.к. токена нет).
- Форма логина отображается. Если бэк недоступен — после сабмита будет ошибка в `NMessage` (это ок, проверь только UI).
- Клик «Зарегистрироваться» → `/register`.
- При ручном вводе `/:pathMatch` — 404 страница.

- [ ] **Step 9: Commit**

```bash
git add -A
git commit -m "feat: add router with auth guard and login/register views"
```

---

## Task 7: Topics API layer

**Files:**
- Create: `src/api/topics.js`

**Interfaces:**
- Consumes: `http` from `src/api/http.js`
- Produces:
  - `list()` → `GET /topics` → `Topic[]`
  - `create({ name })` → `POST /topics` → `Topic`
  - `remove(id)` → `DELETE /topics/:id`
  - `subscribe(id)` → `POST /topics/:id/subscribe` → `{ subscribed }`
  - `unsubscribe(id)` → `DELETE /topics/:id/subscribe` → `{ subscribed }`

- [ ] **Step 1: Создать `src/api/topics.js`**

```js
import { http } from './http'

export function list() {
  return http.get('/topics').then((r) => r.data)
}

export function create(payload) {
  return http.post('/topics', payload).then((r) => r.data)
}

export function remove(id) {
  return http.delete(`/topics/${id}`).then((r) => r.data)
}

export function subscribe(id) {
  return http.post(`/topics/${id}/subscribe`).then((r) => r.data)
}

export function unsubscribe(id) {
  return http.delete(`/topics/${id}/subscribe`).then((r) => r.data)
}
```

- [ ] **Step 2: Commit**

```bash
git add -A
git commit -m "feat: add topics API layer"
```

---

## Task 8: Pinia topics store

**Files:**
- Create: `src/stores/topics.js`

**Interfaces:**
- Produces:
  - `useTopicsStore()` → Pinia:
    - state: `fixedTopics: []`, `userTopics: []`, `status: 'idle'|'loading'|'error'`
    - getters: `allTopics`, `subscribedTopics`
    - actions: `load()`, `subscribe(id)`, `unsubscribe(id)`, `createCustom(name)`, `deleteCustom(id)`

- [ ] **Step 1: Создать `src/stores/topics.js`**

```js
import { defineStore } from 'pinia'
import * as topicsApi from '../api/topics'

export const useTopicsStore = defineStore('topics', {
  state: () => ({
    fixedTopics: [],
    userTopics: [],
    status: 'idle',
  }),
  getters: {
    allTopics: (state) => [...state.fixedTopics, ...state.userTopics],
    subscribedTopics(state) {
      return [...state.fixedTopics, ...state.userTopics].filter((t) => t.subscribed)
    },
  },
  actions: {
    async load() {
      this.status = 'loading'
      try {
        const topics = await topicsApi.list()
        this.fixedTopics = topics.filter((t) => t.kind === 'fixed')
        this.userTopics = topics.filter((t) => t.kind === 'user')
        this.status = 'idle'
      } catch (e) {
        this.status = 'error'
        throw e
      }
    },
    findInState(id) {
      return this.fixedTopics.find((t) => t.id === id) || this.userTopics.find((t) => t.id === id)
    },
    async subscribe(id) {
      await topicsApi.subscribe(id)
      const topic = this.findInState(id)
      if (topic) topic.subscribed = true
    },
    async unsubscribe(id) {
      await topicsApi.unsubscribe(id)
      const topic = this.findInState(id)
      if (topic) topic.subscribed = false
    },
    async createCustom(name) {
      const topic = await topicsApi.create({ name })
      this.userTopics.push(topic)
      return topic
    },
    async deleteCustom(id) {
      await topicsApi.remove(id)
      this.userTopics = this.userTopics.filter((t) => t.id !== id)
    },
  },
})
```

- [ ] **Step 2: Commit**

```bash
git add -A
git commit -m "feat: add Pinia topics store"
```

---

## Task 9: TopicsView (главная) + TopicCard

**Files:**
- Create: `src/components/TopicCard.vue`
- Modify: `src/views/TopicsView.vue` (полная реализация), `src/components/AppLayout.vue` (оборачиваем TopicsView снаружи)

**Interfaces:**
- Consumes: `useTopicsStore`, `useAuthStore`, router
- Produces: рабочая главная страница со списком тем, подписками, созданием/удалением своих тегов.

- [ ] **Step 1: Создать `src/components/TopicCard.vue`**

```vue
<script setup>
import { NCard, NButton, NSpace, NTag } from 'naive-ui'

const props = defineProps({
  topic: { type: Object, required: true },
})

const emit = defineEmits(['toggle-subscribe', 'delete'])
</script>

<template>
  <NCard hoverable>
    <NSpace align="center" justify="space-between">
      <NSpace align="center">
        <span style="font-weight: 600;">{{ topic.name }}</span>
        <NTag :type="topic.kind === 'user' ? 'info' : 'default'" size="small">
          {{ topic.kind === 'user' ? 'мой тег' : 'тема' }}
        </NTag>
      </NSpace>
      <NSpace align="center">
        <NButton
          size="small"
          :type="topic.subscribed ? 'error' : 'primary'"
          ghost
          @click="emit('toggle-subscribe', topic)"
        >
          {{ topic.subscribed ? 'Отписаться' : 'Подписаться' }}
        </NButton>
        <NButton
          v-if="topic.kind === 'user'"
          size="small"
          quaternary
          type="error"
          @click="emit('delete', topic)"
        >
          Удалить
        </NButton>
        <NButton
          v-if="topic.subscribed"
          size="small"
          text
          @click="$router.push(`/topics/${topic.id}`)"
        >
          Открыть ленту →
        </NButton>
      </NSpace>
    </NSpace>
  </NCard>
</template>
```

- [ ] **Step 2: Переписать `src/views/TopicsView.vue`**

```vue
<script setup>
import { onMounted, ref } from 'vue'
import { useRouter } from 'vue-router'
import {
  NSpace, NButton, NInput, NCard, NGrid, NGridItem, NEmpty, NSpin, useMessage, useDialog,
} from 'naive-ui'
import AppLayout from '../components/AppLayout.vue'
import TopicCard from '../components/TopicCard.vue'
import { useTopicsStore } from '../stores/topics'

const router = useRouter()
const message = useMessage()
const dialog = useDialog()
const topics = useTopicsStore()

const newTagName = ref('')
const creating = ref(false)

onMounted(async () => {
  try {
    await topics.load()
  } catch (e) {
    message.error('Не удалось загрузить темы')
  }
})

async function toggleSubscribe(topic) {
  try {
    if (topic.subscribed) {
      await topics.unsubscribe(topic.id)
    } else {
      await topics.subscribe(topic.id)
    }
  } catch (e) {
    message.error('Действие не удалось')
  }
}

async function createTag() {
  const name = newTagName.value.trim()
  if (name.length < 2 || name.length > 40) {
    message.warning('Имя темы: 2–40 символов')
    return
  }
  creating.value = true
  try {
    await topics.createCustom(name)
    newTagName.value = ''
    message.success('Тема добавлена')
  } catch (e) {
    const msg = e.response?.data?.error?.message || 'Не удалось создать тему'
    message.error(msg)
  } finally {
    creating.value = false
  }
}

function confirmDelete(topic) {
  dialog.warning({
    title: 'Удалить тему?',
    content: `Тема «${topic.name}» будет удалена.`,
    positiveText: 'Удалить',
    negativeText: 'Отмена',
    onPositiveClick: async () => {
      try {
        await topics.deleteCustom(topic.id)
        message.success('Тема удалена')
      } catch (e) {
        const msg = e.response?.data?.error?.message || 'Не удалось удалить'
        message.error(msg)
      }
    },
  })
}
</script>

<template>
  <AppLayout>
    <NSpace vertical size="large">
      <NCard title="Создать свою тему">
        <NSpace>
          <NInput
            v-model:value="newTagName"
            placeholder="Название темы (2–40 символов)"
            style="max-width: 320px;"
            @keyup.enter="createTag"
          />
          <NButton type="primary" :loading="creating" @click="createTag">Добавить</NButton>
        </NSpace>
      </NCard>

      <div v-if="topics.status === 'loading'"><NSpin /></div>

      <NEmpty
        v-else-if="topics.allTopics.length === 0"
        description="Тем пока нет"
      />

      <NGrid v-else cols="1" responsive="screen" :x-gap="12" :y-gap="12">
        <NGridItem v-for="topic in topics.allTopics" :key="topic.id">
          <TopicCard
            :topic="topic"
            @toggle-subscribe="toggleSubscribe"
            @delete="confirmDelete"
          />
        </NGridItem>
      </NGrid>
    </NSpace>
  </AppLayout>
</template>
```

- [ ] **Step 3: Проверить в браузере**

Run: `npm run dev`
Expected: после логина (можно временно закомментировать guard в router и перейди на `/` без бэка, либо дождаться бэка) — структура страницы: форма создания темы сверху, ниже список TopicCard. При недоступном бэке будет NEmpty + message об ошибке. Проверь только UI-рендер.

- [ ] **Step 4: Commit**

```bash
git add -A
git commit -m "feat: implement TopicsView with topic cards and CRUD"
```

---

## Task 10: News API layer

**Files:**
- Create: `src/api/news.js`

**Interfaces:**
- Produces:
  - `list({ topic, page, pageSize })` → `GET /news?topic=&page=&pageSize=` → `{ items, page, pageSize, total, hasMore }`
  - `get(id)` → `GET /news/:id` → `News` (с `body: string[]`)
  - `markRead(id)` → `POST /news/:id/read` → `{ read: true }`
  - `unmarkRead(id)` → `DELETE /news/:id/read` → `{ read: false }`

- [ ] **Step 1: Создать `src/api/news.js`**

```js
import { http } from './http'

export function list({ topic, page = 1, pageSize = 20 }) {
  return http
    .get('/news', { params: { topic, page, pageSize } })
    .then((r) => r.data)
}

export function get(id) {
  return http.get(`/news/${id}`).then((r) => r.data)
}

export function markRead(id) {
  return http.post(`/news/${id}/read`).then((r) => r.data)
}

export function unmarkRead(id) {
  return http.delete(`/news/${id}/read`).then((r) => r.data)
}
```

- [ ] **Step 2: Commit**

```bash
git add -A
git commit -m "feat: add news API layer"
```

---

## Task 11: Pinia news store

**Files:**
- Create: `src/stores/news.js`

**Interfaces:**
- Produces:
  - `useNewsStore()` → Pinia:
    - state: `feedsByTopic: {}` (объект topicId → `{ items, page, pageSize, hasMore, loading, error }`), `currentNews: null`, `currentLoading: false`
    - actions: `loadFeed(topicId, page?)`, `loadNews(newsId)`, `markRead(newsId)`, `unmarkRead(newsId)`, `toggleRead(newsId)`

- [ ] **Step 1: Создать `src/stores/news.js`**

```js
import { defineStore } from 'pinia'
import * as newsApi from '../api/news'

export const useNewsStore = defineStore('news', {
  state: () => ({
    feedsByTopic: {},
    currentNews: null,
    currentLoading: false,
  }),
  actions: {
    ensureFeed(topicId) {
      if (!this.feedsByTopic[topicId]) {
        this.feedsByTopic[topicId] = {
          items: [],
          page: 0,
          pageSize: 20,
          hasMore: true,
          loading: false,
          error: false,
        }
      }
      return this.feedsByTopic[topicId]
    },
    async loadFeed(topicId, page) {
      const feed = this.ensureFeed(topicId)
      if (feed.loading || !feed.hasMore) return
      feed.loading = true
      feed.error = false
      try {
        const targetPage = page || feed.page + 1
        const res = await newsApi.list({ topic: topicId, page: targetPage, pageSize: feed.pageSize })
        feed.items.push(...res.items)
        feed.page = res.page
        feed.hasMore = !!res.hasMore
      } catch (e) {
        feed.error = true
        throw e
      } finally {
        feed.loading = false
      }
    },
    async loadNews(newsId) {
      this.currentLoading = true
      try {
        this.currentNews = await newsApi.get(newsId)
        return this.currentNews
      } finally {
        this.currentLoading = false
      }
    },
    updateReadInFeeds(newsId, value) {
      for (const topicId in this.feedsByTopic) {
        const item = this.feedsByTopic[topicId].items.find((n) => n.id === newsId)
        if (item) item.read = value
      }
    },
    async markRead(newsId) {
      await newsApi.markRead(newsId)
      if (this.currentNews?.id === newsId) this.currentNews.read = true
      this.updateReadInFeeds(newsId, true)
    },
    async unmarkRead(newsId) {
      await newsApi.unmarkRead(newsId)
      if (this.currentNews?.id === newsId) this.currentNews.read = false
      this.updateReadInFeeds(newsId, false)
    },
    async toggleRead(newsId) {
      if (this.currentNews?.id === newsId) {
        if (this.currentNews.read) await this.unmarkRead(newsId)
        else await this.markRead(newsId)
      }
    },
  },
})
```

- [ ] **Step 2: Commit**

```bash
git add -A
git commit -m "feat: add Pinia news store"
```

---

## Task 12: useInfiniteScroll composable + InfiniteScrollSentinel

**Files:**
- Create: `src/composables/useInfiniteScroll.js`, `src/components/InfiniteScrollSentinel.vue`

**Interfaces:**
- Produces:
  - `useInfiniteScroll(onReach)` → `{ stop, start }` (вешает IntersectionObserver на sentinel-элемент, переданный через ref; `onReach` вызывается при попадании во viewport; дизжойнтинг для избежания дублей — caller сам контролирует `loading`)
  - `InfiniteScrollSentinel` с prop `loading: boolean` и emit `reach-bottom`

- [ ] **Step 1: Создать `src/composables/useInfiniteScroll.js`**

```js
import { onBeforeUnmount, onMounted, ref } from 'vue'

export function useInfiniteScroll(onReach, options = {}) {
  const sentinel = ref(null)
  let observer = null

  const { rootMargin = '200px' } = options

  onMounted(() => {
    if (!sentinel.value) return
    observer = new IntersectionObserver(
      (entries) => {
        if (entries[0].isIntersecting) onReach()
      },
      { rootMargin }
    )
    observer.observe(sentinel.value)
  })

  onBeforeUnmount(() => {
    if (observer) observer.disconnect()
  })

  return { sentinel }
}
```

`rootMargin: '200px'` — подгрузка чуть раньше, чем sentinel реально виден.

- [ ] **Step 2: Создать `src/components/InfiniteScrollSentinel.vue`**

```vue
<script setup>
import { NSpin } from 'naive-ui'
import { useInfiniteScroll } from '../composables/useInfiniteScroll'

const props = defineProps({
  loading: { type: Boolean, default: false },
})

const emit = defineEmits(['reach-bottom'])

const { sentinel } = useInfiniteScroll(() => {
  if (!props.loading) emit('reach-bottom')
})
</script>

<template>
  <div ref="sentinel" style="height: 1px;"></div>
  <div v-if="loading" style="text-align: center; padding: 16px;">
    <NSpin />
  </div>
</template>
```

- [ ] **Step 3: Commit**

```bash
git add -A
git commit -m "feat: add infinite scroll composable and sentinel component"
```

---

## Task 13: NewsCard + ReadBadge + TopicChip components

**Files:**
- Create: `src/components/ReadBadge.vue`, `src/components/TopicChip.vue`, `src/components/NewsCard.vue`

**Interfaces:**
- Produces:
  - `ReadBadge` (prop `read: boolean`) — NTag «Прочитано»/«Новое»
  - `TopicChip` (prop `topic: { id, name, slug }`) — кликабельный бейдж темы → переход на `/topics/:id`
  - `NewsCard` (props `news: News`) — карточка с обложкой, заголовком, summary, датой, TopicChip, ReadBadge; клик → `/news/:id`

- [ ] **Step 1: Создать `src/components/ReadBadge.vue`**

```vue
<script setup>
import { NTag } from 'naive-ui'
defineProps({ read: { type: Boolean, default: false } })
</script>

<template>
  <NTag :type="read ? 'success' : 'warning'" size="small">
    {{ read ? 'Прочитано' : 'Новое' }}
  </NTag>
</template>
```

- [ ] **Step 2: Создать `src/components/TopicChip.vue`**

```vue
<script setup>
import { useRouter } from 'vue-router'
import { NTag } from 'naive-ui'

const props = defineProps({ topic: { type: Object, required: true } })
const router = useRouter()
</script>

<template>
  <NTag
    size="small"
    round
    :bordered="false"
    color="#18a05808"
    style="cursor: pointer;"
    @click="router.push(`/topics/${topic.id}`)"
  >
    {{ topic.name }}
  </NTag>
</template>
```

- [ ] **Step 3: Создать `src/components/NewsCard.vue`**

```vue
<script setup>
import { useRouter } from 'vue-router'
import { NCard, NSpace } from 'naive-ui'
import ReadBadge from './ReadBadge.vue'
import TopicChip from './TopicChip.vue'

const props = defineProps({ news: { type: Object, required: true } })
const router = useRouter()

function formatDate(iso) {
  if (!iso) return ''
  return new Date(iso).toLocaleDateString('ru-RU', { day: 'numeric', month: 'long', year: 'numeric' })
}
</script>

<template>
  <NCard hoverable @click="router.push(`/news/${news.id}`)">
    <template #cover v-if="news.coverUrl">
      <img :src="news.coverUrl" alt="" style="width: 100%; max-height: 220px; object-fit: cover;" />
    </template>
    <NSpace vertical size="small">
      <NSpace align="center">
        <TopicChip v-if="news.topic" :topic="news.topic" />
        <ReadBadge :read="news.read" />
      </NSpace>
      <h3 style="margin: 0;">{{ news.title }}</h3>
      <p style="margin: 0; color: var(--text-color-3);">{{ news.summary }}</p>
      <NSpace align="center" justify="space-between">
        <span style="font-size: 12px; color: var(--text-color-3);">{{ formatDate(news.publishedAt) }}</span>
        <span v-if="news.source" style="font-size: 12px; color: var(--text-color-3);">{{ news.source }}</span>
      </NSpace>
    </NSpace>
  </NCard>
</template>
```

- [ ] **Step 4: Commit**

```bash
git add -A
git commit -m "feat: add NewsCard, ReadBadge, TopicChip components"
```

---

## Task 14: FeedView (лента с infinite scroll)

**Files:**
- Create: `src/views/FeedView.vue`
- Modify: `src/router/index.js` (добавить `/topics/:topicId`)

**Interfaces:**
- Consumes: `useNewsStore`, `useTopicsStore`, `InfiniteScrollSentinel`, `NewsCard`, `AppLayout`

- [ ] **Step 1: Создать `src/views/FeedView.vue`**

```vue
<script setup>
import { onMounted, computed, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { NSpace, NEmpty, NButton, NSpin, useMessage } from 'naive-ui'
import AppLayout from '../components/AppLayout.vue'
import NewsCard from '../components/NewsCard.vue'
import InfiniteScrollSentinel from '../components/InfiniteScrollSentinel.vue'
import { useNewsStore } from '../stores/news'
import { useTopicsStore } from '../stores/topics'

const route = useRoute()
const router = useRouter()
const message = useMessage()
const news = useNewsStore()
const topics = useTopicsStore()

const topicId = computed(() => route.params.topicId)
const feed = computed(() => news.feedsByTopic[topicId.value] || { items: [], hasMore: true, loading: false, error: false })

const currentTopic = computed(() => topics.allTopics.find((t) => t.id === topicId.value))

async function loadMore() {
  try {
    await news.loadFeed(topicId.value)
  } catch (e) {
    message.error('Не удалось загрузить новости')
  }
}

onMounted(async () => {
  if (topics.allTopics.length === 0) {
    try { await topics.load() } catch (_) {}
  }
  await loadMore()
})

watch(topicId, async () => {
  if (!feed.value.items.length) await loadMore()
})
</script>

<template>
  <AppLayout>
    <NSpace vertical size="large">
      <div>
        <NButton text @click="router.push('/')">← Все темы</NButton>
        <h2 style="margin: 8px 0 0;">{{ currentTopic?.name || 'Лента' }}</h2>
      </div>

      <NEmpty v-if="!feed.loading && !feed.error && feed.items.length === 0 && !feed.hasMore" description="Новостей нет" />

      <NSpace vertical v-else>
        <NewsCard v-for="item in feed.items" :key="item.id" :news="item" />
      </NSpace>

      <div v-if="feed.error" style="text-align: center;">
        <NButton @click="loadMore">Повторить</NButton>
      </div>

      <InfiniteScrollSentinel :loading="feed.loading" @reach-bottom="loadMore" />

      <div v-if="!feed.hasMore && feed.items.length > 0" style="text-align: center; color: var(--text-color-3); padding: 16px;">
        Больше нет
      </div>
    </NSpace>
  </AppLayout>
</template>
```

- [ ] **Step 2: Добавить маршрут в `src/router/index.js`**

В массив `routes` добавь (между `'/'` и `':pathMatch'`):

```js
{
  path: '/topics/:topicId',
  name: 'feed',
  component: () => import('../views/FeedView.vue'),
  meta: { auth: true },
},
```

- [ ] **Step 3: Проверить**

Run: `npm run dev`
Expected: при наличии тем и залогиненности — клик «Открыть ленту →» на TopicCard открывает `/topics/:id`. Если бэк недоступен — NEmpty/ошибка с кнопкой повтора. Структура UI (заголовок темы, кнопка «← Все темы») рендерится.

- [ ] **Step 4: Commit**

```bash
git add -A
git commit -m "feat: implement FeedView with infinite scroll"
```

---

## Task 15: useReadStatus composable

**Files:**
- Create: `src/composables/useReadStatus.js`

**Interfaces:**
- Produces:
  - `useReadStatus()` → `{ markOnReachBottom(newsId), toggle(newsId) }` — обёртка над `useNewsStore`, с защитой от дублей markRead.

- [ ] **Step 1: Создать `src/composables/useReadStatus.js`**

```js
import { useNewsStore } from '../stores/news'

export function useReadStatus() {
  const news = useNewsStore()
  const marking = new Set()

  async function markOnReachBottom(newsId) {
    const current = news.currentNews
    if (!current || current.id !== newsId) return
    if (current.read) return
    if (marking.has(newsId)) return
    marking.add(newsId)
    try {
      await news.markRead(newsId)
    } finally {
      marking.delete(newsId)
    }
  }

  async function toggle(newsId) {
    await news.toggleRead(newsId)
  }

  return { markOnReachBottom, toggle }
}
```

- [ ] **Step 2: Commit**

```bash
git add -A
git commit -m "feat: add useReadStatus composable"
```

---

## Task 16: NewsItemView (детальная страница + автопометка)

**Files:**
- Create: `src/views/NewsItemView.vue`
- Modify: `src/router/index.js` (добавить `/news/:newsId`)

**Interfaces:**
- Consumes: `useNewsStore`, `useTopicsStore`, `useReadStatus`, `ReadBadge`, `TopicChip`, `InfiniteScrollSentinel`, `AppLayout`

- [ ] **Step 1: Создать `src/views/NewsItemView.vue`**

```vue
<script setup>
import { onMounted, ref, computed } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { NSpace, NButton, NSpin, useMessage } from 'naive-ui'
import AppLayout from '../components/AppLayout.vue'
import ReadBadge from '../components/ReadBadge.vue'
import TopicChip from '../components/TopicChip.vue'
import InfiniteScrollSentinel from '../components/InfiniteScrollSentinel.vue'
import { useNewsStore } from '../stores/news'
import { useReadStatus } from '../composables/useReadStatus'

const route = useRoute()
const router = useRouter()
const message = useMessage()
const news = useNewsStore()
const { markOnReachBottom, toggle } = useReadStatus()

const newsId = computed(() => route.params.newsId)
const sentinel = ref(null)
let observer = null

async function loadCurrent() {
  try {
    await news.loadNews(newsId.value)
  } catch (e) {
    if (e.response?.status === 404) {
      router.replace('/404')
    } else {
      message.error('Не удалось загрузить новость')
    }
  }
}

onMounted(async () => {
  await loadCurrent()
  if (sentinel.value) {
    observer = new IntersectionObserver(
      (entries) => {
        if (entries[0].isIntersecting) markOnReachBottom(newsId.value)
      },
      { rootMargin: '0px' }
    )
    observer.observe(sentinel.value)
  }
})

import { onBeforeUnmount } from 'vue'
onBeforeUnmount(() => {
  if (observer) observer.disconnect()
})

function formatDate(iso) {
  if (!iso) return ''
  return new Date(iso).toLocaleDateString('ru-RU', { day: 'numeric', month: 'long', year: 'numeric', hour: '2-digit', minute: '2-digit' })
}
</script>

<template>
  <AppLayout>
    <div v-if="news.currentLoading" style="text-align: center; padding: 48px;"><NSpin /></div>

    <NSpace v-else-if="news.currentNews" vertical size="large">
      <NButton text @click="router.back()">← Назад</NButton>

      <NSpace align="center">
        <TopicChip v-if="news.currentNews.topic" :topic="news.currentNews.topic" />
        <ReadBadge :read="news.currentNews.read" />
      </NSpace>

      <img
        v-if="news.currentNews.coverUrl"
        :src="news.currentNews.coverUrl"
        alt=""
        style="width: 100%; max-height: 420px; object-fit: cover; border-radius: 8px;"
      />

      <h1 style="margin: 0;">{{ news.currentNews.title }}</h1>

      <NSpace align="center" justify="space-between">
        <span style="color: var(--text-color-3); font-size: 13px;">
          {{ formatDate(news.currentNews.publishedAt) }}
        </span>
        <span v-if="news.currentNews.source" style="color: var(--text-color-3); font-size: 13px;">
          {{ news.currentNews.source }}
        </span>
      </NSpace>

      <article>
        <p v-for="(para, i) in news.currentNews.body" :key="i" style="line-height: 1.7;">
          {{ para }}
        </p>
      </article>

      <NSpace>
        <NButton
          size="small"
          :type="news.currentNews.read ? 'warning' : 'success'"
          @click="toggle(newsId)"
        >
          {{ news.currentNews.read ? 'Снять отметку' : 'Отметить прочитанным' }}
        </NButton>
      </NSpace>

      <div ref="sentinel" style="height: 1px;"></div>
    </NSpace>
  </AppLayout>
</template>
```

- [ ] **Step 2: Добавить маршрут в `src/router/index.js`**

```js
{
  path: '/news/:newsId',
  name: 'news',
  component: () => import('../views/NewsItemView.vue'),
  meta: { auth: true },
},
```

- [ ] **Step 3: Проверить**

Run: `npm run dev`
Expected: из ленты клик по NewsCard → `/news/:id`. Страница рендерит обложку, заголовок, дату, источник, TopicChip, параграфы текста, кнопку «Снять отметку/Отметить». При долистывании вниз (когда sentinel во viewport) — должен сработать POST `/read` (проверь во вкладке Network; если бэк недоступен — будет 401/ошибка, это норма для проверки UI).

- [ ] **Step 4: Commit**

```bash
git add -A
git commit -m "feat: implement NewsItemView with auto mark-read on scroll"
```

---

## Task 17: AppHeader — аватар + логаут

**Files:**
- Modify: `src/components/AppHeader.vue`, `src/components/AppLayout.vue` (пробросить слот/контент), `src/views/TopicsView.vue`, `src/views/FeedView.vue`, `src/views/NewsItemView.vue` — уже используют AppLayout, менять не нужно, если AppLayout прокидывает default-слот. AppHeader должен показывать email юзера и кнопку «Выйти».

- [ ] **Step 1: Обновить `src/components/AppHeader.vue`**

```vue
<script setup>
import { computed } from 'vue'
import { useRouter } from 'vue-router'
import { NLayoutHeader, NSpace, NButton, NText, useMessage } from 'naive-ui'
import ThemeToggle from './ThemeToggle.vue'
import { useAuthStore } from '../stores/auth'

const router = useRouter()
const message = useMessage()
const auth = useAuthStore()

const displayName = computed(() => auth.user?.displayName || auth.user?.email || 'Профиль')

async function handleLogout() {
  await auth.logout()
  message.success('Вы вышли')
  router.replace('/login')
}
</script>

<template>
  <NLayoutHeader bordered style="height: 64px; display: flex; align-items: center; padding: 0 24px;">
    <NSpace align="center" justify="space-between" style="width: 100%;">
      <RouterLink to="/" style="font-weight: 700; font-size: 20px; color: inherit; text-decoration: none;">
        Новости
      </RouterLink>
      <NSpace align="center">
        <NText depth="3" style="font-size: 13px;">{{ displayName }}</NText>
        <NButton size="small" quaternary @click="handleLogout">Выйти</NButton>
        <ThemeToggle />
      </NSpace>
    </NSpace>
  </NLayoutHeader>
</template>
```

- [ ] **Step 2: Проверить**

Run: `npm run dev`
Expected: в шапке (на залогиненных экранах) виден email/displayName юзера и кнопка «Выйти». Клик по «Выйти» — logout + редирект на `/login`. (Если бэк недоступен и `fetchMe` упал — `displayName` покажет «Профиль».)

- [ ] **Step 3: Commit**

```bash
git add -A
git commit -m "feat: add user display and logout in header"
```

---

## Task 18: Build verification

**Files:** — (без изменений кода, только проверка сборки)

- [ ] **Step 1: Запустить production-сборку**

Run: `npm run build`
Expected: Vite собирает проект без ошибок, в `dist/` появляются `index.html`, `assets/*.js`, `assets/*.css`.

- [ ] **Step 2: Проверить preview**

Run: `npm run preview`
Expected: сервер поднимается на `http://localhost:4173`, страница открывается (логин-экран, т.к. токена нет). Без ошибок в консоли.

- [ ] **Step 3: Зафиксировать финальный коммит (если были правки)**

```bash
git status
# если есть изменения:
git add -A
git commit -m "chore: build verification"
```

---

## Task 19: Передать API-контракт тимейту

**Files:** — (коммуникация)

- [ ] **Step 1: Отправить тимейту файл `docs/api-contract.md`**

Передай файл целиком (или ссылку на репо). Уточни у тимейта:
- Порт бэка для `vite.config.js` → `server.proxy['/api'].target`.
- Совпадает ли формат ошибок `{ error: { code, message, fields? } }` — если нет, надо согласовать.
- Валидные ли имена полей (`kind`, `subscribed`, `coverUrl`, `body: string[]`, `hasMore`).
- Реализует ли он идемпотентность `/read` и `/subscribe`.

- [ ] **Step 2: При необходимости поправить `vite.config.js` под реальный порт бэка**

Если тимейт сказал другой порт — обнови `target` в `vite.config.js` и закоммить:

```bash
git add vite.config.js
git commit -m "chore: update backend proxy target port"
```

---

## Финальная проверка (после того как бэк будет готов)

Полный ручной smoke-тест по критериям успеха из спеки (`docs/superpowers/specs/2026-07-14-news-frontend-design.md`, раздел 14):

1. Регистрация нового юзера → автоматический логин → `/`.
2. Логаут → редирект на `/login`.
3. Логин существующим юзером.
4. На `/` видны фиксированные темы; можно создать свой тег.
5. Подписка/отписка от темы — состояние сохраняется после перезагрузки страницы.
6. Клик «Открыть ленту →» → `/topics/:id`, лента подгружается по скроллу.
7. Клик по NewsCard → `/news/:id`, рендерится обложка + текст параграфами.
8. Долистать до конца → новость помечается прочитанной (ReadBadge меняется, в Network виден `POST /read`).
9. Клик «Снять отметку» → `DELETE /read`, бейдж меняется обратно.
10. Переключатель ☀️/🌙 в шапке меняет тему; тема сохраняется после перезагрузки.
11. Умышленно подождать истечения access-токена (или вручную удалить его из localStorage) → следующий запрос должен автоматически silent-refresh-нуться и пройти.
12. `npm run build` → `dist/` собирается без ошибок.

---

## Self-Review (выполнено автором плана)

- **Spec coverage:** все требования спеки покрыты задачами — авторизация (T4-T6), темы (T7-T9), лента с infinite scroll (T10-T12, T14), детальная страница и автопометка (T15-T16), тёмная тема (T2), логаут (T17), сборка (T18), интеграция с бэком (T19). Поиск отсутствует по спеке — не покрывается намеренно.
- **Placeholders:** нет TBD/TODO; весь код приведён полностью.
- **Type consistency:** имена функций/сторов/компонентов согласованы между задачами (`useAuthStore`, `useTopicsStore`, `useNewsStore`, `markOnReachBottom`, `toggle`, `feedsByTopic`, `currentNews` и т.д.).
