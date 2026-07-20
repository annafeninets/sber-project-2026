import { http } from './http'

export function list() {
  return http.get('/topics').then((response) => response.data)
}

export async function create(payload) {
  const response = await http.post('/topics', { name: payload.name })
  const collection = await run(response.data.id)
  return { ...response.data, collectionStatus: collection.status }
}

export function run(id) {
  return http.post(`/topics/${id}/run`, null, { params: { limit: 20 } }).then((response) => response.data)
}

export function remove(id) {
  return http.delete(`/topics/${id}`).then((response) => response.data)
}

export function subscribe(id) {
  return http.post(`/topics/${id}/subscribe`).then((response) => response.data)
}

export function unsubscribe(id) {
  return http.delete(`/topics/${id}/subscribe`).then((response) => response.data)
}
