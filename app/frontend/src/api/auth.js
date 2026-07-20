import { http } from './http'

export function register(payload) {
  return http.post('/auth/register', payload).then((response) => response.data)
}

export function login(payload) {
  return http.post('/auth/login', payload).then((response) => response.data)
}

export function refresh() {
  return http.post('/auth/refresh').then((response) => response.data)
}

export function logout() {
  return http.post('/auth/logout')
}

export function me() {
  return http.get('/auth/me').then((response) => response.data)
}
