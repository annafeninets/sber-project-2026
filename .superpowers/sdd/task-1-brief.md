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
