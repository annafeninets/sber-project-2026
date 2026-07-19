import { http } from './http'

export async function list({ topic, page = 1, pageSize = 20 }) {
  return http.get('/news', { params: { topic, page, pageSize } }).then((response) => response.data)
}

export function get(id) {
  return http.get(`/news/${id}`).then((r) => r.data)
}

export function markRead(id) {
  return http.post(`/news/${id}/read`).then((r) => r.data)
}

export function unmarkRead(id) {
  return http.delete(`/news/${id}/read`).then((r) => r.data)
}
