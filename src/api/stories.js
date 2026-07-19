import { http } from './http'

export function list({ topic, limit = 100 } = {}) {
  return http.get('/stories', { params: { topic, limit } }).then((response) => response.data)
}

export function get(id) {
  return http.get(`/stories/${id}`).then((response) => response.data)
}
