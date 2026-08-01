import { useNewsStore } from '../stores/news'

export function useReadStatus() {
  const news = useNewsStore()
  const marking = new Set()

  async function markOnReachBottom(newsId) {
    const current = news.currentNews
    if (!current || current.id !== newsId) return
    if (current.read) return
    if (marking.has(newsId)) return
    marking.add(newsId)
    try {
      await news.markRead(newsId)
    } finally {
      marking.delete(newsId)
    }
  }

  async function toggle(newsId) {
    await news.toggleRead(newsId)
  }

  return { markOnReachBottom, toggle }
}