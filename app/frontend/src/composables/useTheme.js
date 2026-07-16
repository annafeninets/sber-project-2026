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