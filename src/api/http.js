import axios from 'axios'
import { installMock } from './mock.js'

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

http.interceptors.request.use((config) => {
  const token = localStorage.getItem(ACCESS_KEY)
  if (token) config.headers.Authorization = `Bearer ${token}`
  return config
})

http.interceptors.response.use(
  (response) => response,
  (error) => {
    if (error.response?.status === 401) onAuthFailure()
    return Promise.reject(error)
  }
)

if (import.meta.env.VITE_USE_MOCK === 'true') {
  installMock(http)
}
