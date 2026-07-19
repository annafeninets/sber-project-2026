import { http } from './http'

export async function list() {
  return http.get('/topics').then((response) => response.data)
}

export async function create(payload) {
  return http.post('/topics', payload).then((response) => response.data)
}

export function run(id) {
  return http.post(`/topics/${id}/run`, null, { params: { limit: 20 } }).then((r) => r.data)
}

export function job(taskId) {
  return http.get(`/jobs/${taskId}`).then((r) => r.data)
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

export function sources(id) {
  return http.get(`/topics/${id}/sources`).then((r) => r.data.items)
}
