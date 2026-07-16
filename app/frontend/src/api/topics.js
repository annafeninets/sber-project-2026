import { http } from './http'

const ACCESS_KEY = 'news_access_token'

function currentUserId() {
  const userId = localStorage.getItem(ACCESS_KEY)
  if (!userId) throw new Error('Demo session is missing')
  return userId
}

function normalize(topic, subscribed = false) {
  return {
    id: String(topic.id),
    name: topic.label || topic.query,
    slug: String(topic.id),
    kind: topic.is_system ? 'fixed' : 'user',
    subscribed,
  }
}

export async function list() {
  const userId = currentUserId()
  const [topicsResponse, subscriptionsResponse] = await Promise.all([
    http.get('/topics'),
    http.get(`/users/${userId}/topics`),
  ])
  const subscribedIds = new Set(subscriptionsResponse.data.map((topic) => String(topic.id)))
  return topicsResponse.data.map((topic) => normalize(topic, subscribedIds.has(String(topic.id))))
}

export async function create(payload) {
  const userId = currentUserId()
  const response = await http.post('/topics', {
    query: payload.name,
    label: payload.name,
    is_system: false,
  })
  await http.post(`/users/${userId}/topics/${response.data.id}`)
  const collection = await run(response.data.id)
  return { ...normalize(response.data, true), collectionStatus: collection.status }
}

export function run(id) {
  return http.post(`/topics/${id}/run`, null, { params: { limit: 20 } }).then((r) => r.data)
}

export function remove(id) {
  return http.delete(`/topics/${id}`).then((r) => r.data)
}

export function subscribe(id) {
  return http.post(`/users/${currentUserId()}/topics/${id}`).then((r) => r.data)
}

export function unsubscribe(id) {
  return http.delete(`/users/${currentUserId()}/topics/${id}`).then((r) => r.data)
}
