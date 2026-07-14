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