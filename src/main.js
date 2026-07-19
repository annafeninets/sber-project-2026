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
  auth.clearSession()
  window.location.href = '/login'
})

app.mount('#app')
