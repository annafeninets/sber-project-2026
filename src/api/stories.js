import { http } from './http'

export function list({ topic, limit = 100 } = {}) {
  return http.get('/stories', { params: { topic, limit } }).then((response) => response.data)
}

export function get(id) {
  return http.get(`/stories/${id}`).then((response) => response.data)
}

export function markRead(id) {
  return http.post(`/stories/${id}/read`).then((response) => response.data)
}

export function getAction(id) {
  return http.get(`/stories/${id}/actions`).then((response) => response.data)
}

export function updateAction(id, payload) {
  return http.post(`/stories/${id}/actions`, payload).then((response) => response.data)
}
