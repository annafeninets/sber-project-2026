import { http } from './http'

export function list() {
  return http.get('/topics').then((r) => r.data)
}

export function create(payload) {
  return http.post('/topics', payload).then((r) => r.data)
}

export function remove(id) {
  return http.delete(`/topics/${id}`).then((r) => r.data)
}

export function subscribe(id) {
  return http.post(`/topics/${id}/subscribe`).then((r) => r.data)
}

export function unsubscribe(id) {
  return http.delete(`/topics/${id}/subscribe`).then((r) => r.data)
}