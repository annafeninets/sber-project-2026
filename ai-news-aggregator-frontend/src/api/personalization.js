import { http } from './http'

export function listTriggers() {
  return http.get('/triggers').then((response) => response.data)
}

export function createTrigger(topicId) {
  return http.post('/triggers', { topicId }).then((response) => response.data)
}

export function removeTrigger(id) {
  return http.delete(`/triggers/${id}`)
}

export function listNotifications({ unreadOnly = false, limit = 20 } = {}) {
  return http.get('/notifications', { params: { unreadOnly, limit } }).then((response) => response.data)
}

export function markNotificationRead(id) {
  return http.post(`/notifications/${id}/read`).then((response) => response.data)
}

export function clickNotification(id) {
  return http.post(`/notifications/${id}/click`).then((response) => response.data)
}

export function latestDigest(type) {
  return http.get(`/digests/${type}/latest`).then((response) => response.data)
}
