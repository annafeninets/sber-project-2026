import { http } from './http'

export function list({ topic, page = 1, pageSize = 20 }) {
  return http.get('/news', {
    params: { topic, page, pageSize },
  }).then((response) => response.data)
}

export function get(id) {
  return http.get(`/news/${id}`).then((response) => response.data)
}

export function markRead(id) {
  return http.post(`/news/${id}/read`).then((response) => response.data)
}

export function unmarkRead(id) {
  return http.delete(`/news/${id}/read`).then((response) => response.data)
}
