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

if (import.meta.env.VITE_USE_MOCK === 'true') {
  import('./mock.js').then(({ installMock }) => installMock(http))
}
