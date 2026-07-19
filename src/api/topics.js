import { http } from './http'

export async function list() {
  return http.get('/topics').then((response) => response.data)
}

export async function create(payload) {
  const response = await http.post('/topics', payload)
  const collection = await run(response.data.id)
  return { ...response.data, collectionStatus: collection.status, taskId: collection.taskId }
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
