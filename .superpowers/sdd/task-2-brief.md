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