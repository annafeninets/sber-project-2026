import { http } from './http'

const ACCESS_KEY = 'news_access_token'

function currentUserId() {
  return localStorage.getItem(ACCESS_KEY)
}

export function register(payload) {
  return http.post('/users', { email: payload.email }).then((r) => r.data)
}

export function login(payload) {
  return http.post('/users', { email: payload.email }).then((r) => ({
    accessToken: String(r.data.id),
  }))
}

export function refresh() {
  const userId = currentUserId()
  return userId
    ? Promise.resolve({ accessToken: userId })
    : Promise.reject(new Error('Demo session is missing'))
}

export function logout() {
  return Promise.resolve()
}

export function me() {
  const userId = currentUserId()
  if (!userId) return Promise.reject(new Error('Demo session is missing'))
  return http.get(`/users/${userId}`).then((r) => ({
    ...r.data,
    id: String(r.data.id),
    displayName: r.data.email.split('@')[0],
  }))
}
