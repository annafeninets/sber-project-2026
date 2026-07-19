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
  return http.post('/auth/logout')
}

export function me() {
  return http.get('/auth/me').then((r) => r.data)
}

export function changePassword(newPassword) {
  return http.put('/auth/password', { newPassword })
}
