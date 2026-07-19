import axios from 'axios'

const ACCESS_KEY = 'news_access_token'

export const http = axios.create({
  baseURL: import.meta.env.VITE_API_BASE,
  withCredentials: true,
  timeout: 15000,
})

let onAuthFailure = () => {}
let refreshPromise = null
export function setAuthFailureHandler(fn) {
  onAuthFailure = fn
}

http.interceptors.request.use((config) => {
  const token = localStorage.getItem(ACCESS_KEY)
  if (token) config.headers.Authorization = `Bearer ${token}`
  return config
})

http.interceptors.response.use(
  (response) => response,
  async (error) => {
    const request = error.config
    const isAuthRequest = request?.url?.includes('/auth/login') || request?.url?.includes('/auth/register') || request?.url?.includes('/auth/refresh')
    if (error.response?.status !== 401 || request?._retried || isAuthRequest) {
      if (error.response?.status === 401 && !isAuthRequest) onAuthFailure()
      return Promise.reject(error)
    }

    request._retried = true
    try {
      if (!refreshPromise) {
        refreshPromise = axios.post(
          `${import.meta.env.VITE_API_BASE}/auth/refresh`,
          null,
          { withCredentials: true, timeout: 15000 },
        ).finally(() => {
          refreshPromise = null
        })
      }
      const response = await refreshPromise
      const token = response.data.accessToken
      localStorage.setItem(ACCESS_KEY, token)
      request.headers.Authorization = `Bearer ${token}`
      return http(request)
    } catch (refreshError) {
      onAuthFailure()
      return Promise.reject(refreshError)
    }
  }
)
