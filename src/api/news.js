import { http } from './http'

const READ_KEY = 'news_read_articles'

function readIds() {
  try {
    return new Set(JSON.parse(localStorage.getItem(READ_KEY) || '[]').map(String))
  } catch (_) {
    return new Set()
  }
}

function writeReadIds(ids) {
  localStorage.setItem(READ_KEY, JSON.stringify([...ids]))
}

function completeSummary(article, content) {
  if (article.summary) return article.summary
  const normalized = content.replace(/\s+/g, ' ').trim()
  if (!normalized || normalized.endsWith('...') || normalized.endsWith('…')) return article.title
  const sentences = normalized.match(/[^.!?]+[.!?]+(?:["»)]*)/g)
  return sentences?.slice(0, 2).map((sentence) => sentence.trim()).join(' ') || article.title
}

function normalize(article, topic = null) {
  const content = article.content || article.summary || ''
  const paragraphs = content.split(/\n+/).map((value) => value.trim()).filter(Boolean)
  return {
    id: String(article.id),
    title: article.title,
    summary: completeSummary(article, content),
    body: paragraphs.length ? paragraphs : [article.title],
    source: article.source,
    sourceUrl: article.url,
    publishedAt: article.published_date || article.created_at,
    coverUrl: null,
    topic,
    read: readIds().has(String(article.id)),
  }
}

export async function list({ topic, page = 1, pageSize = 20 }) {
  const limit = page * pageSize
  const response = await http.get(`/topics/${topic}/articles`, { params: { limit } })
  const start = (page - 1) * pageSize
  const pageItems = response.data.articles.slice(start, start + pageSize)
  return {
    items: pageItems.map((article) => normalize(article, { id: String(topic), name: '' })),
    page,
    hasMore: response.data.articles.length === limit,
  }
}

export function get(id) {
  return http.get(`/articles/${id}`).then((r) => normalize(r.data))
}

export function markRead(id) {
  const ids = readIds()
  ids.add(String(id))
  writeReadIds(ids)
  return Promise.resolve({ read: true })
}

export function unmarkRead(id) {
  const ids = readIds()
  ids.delete(String(id))
  writeReadIds(ids)
  return Promise.resolve({ read: false })
}
