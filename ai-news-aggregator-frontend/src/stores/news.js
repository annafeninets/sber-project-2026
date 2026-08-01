import { defineStore } from 'pinia'
import * as newsApi from '../api/news'

export const useNewsStore = defineStore('news', {
  state: () => ({
    feedsByTopic: {},
    currentNews: null,
    currentLoading: false,
    filtersByTopic: {},
  }),
  actions: {
    ensureFeed(topicId) {
      if (!this.feedsByTopic[topicId]) {
        this.feedsByTopic[topicId] = {
          items: [],
          page: 0,
          pageSize: 20,
          hasMore: true,
          loading: false,
          error: false,
        }
      }
      return this.feedsByTopic[topicId]
    },
    async loadFeed(topicId, page) {
      const feed = this.ensureFeed(topicId)
      if (feed.loading || !feed.hasMore) return
      feed.loading = true
      feed.error = false
      try {
        const targetPage = page || feed.page + 1
        const res = await newsApi.list({
          topic: topicId,
          page: targetPage,
          pageSize: feed.pageSize,
          ...(this.filtersByTopic[topicId] || {}),
        })
        feed.items.push(...res.items)
        feed.page = res.page
        feed.hasMore = !!res.hasMore
      } catch (e) {
        feed.error = true
        throw e
      } finally {
        feed.loading = false
      }
    },
    async refreshFeed(topicId, filters) {
      if (filters) this.filtersByTopic[topicId] = { ...filters }
      this.feedsByTopic[topicId] = {
        items: [],
        page: 0,
        pageSize: 20,
        hasMore: true,
        loading: false,
        error: false,
      }
      await this.loadFeed(topicId, 1)
      return this.feedsByTopic[topicId]
    },
    async syncLatest(topicId, filters) {
      const feed = this.ensureFeed(topicId)
      if (feed.loading) return feed
      if (filters) this.filtersByTopic[topicId] = { ...filters }
      const res = await newsApi.list({
        topic: topicId,
        page: 1,
        pageSize: feed.pageSize,
        ...(this.filtersByTopic[topicId] || {}),
      })
      const latestIds = new Set(res.items.map((item) => item.id))
      // The API already sorts page one by freshness/importance. Put that
      // page first and retain older pages without duplicating cards.
      feed.items = [
        ...res.items,
        ...feed.items.filter((item) => !latestIds.has(item.id)),
      ]
      feed.page = Math.max(feed.page, res.page)
      feed.hasMore = Boolean(res.hasMore)
      feed.error = false
      return feed
    },
    async loadNews(newsId) {
      this.currentLoading = true
      try {
        this.currentNews = await newsApi.get(newsId)
        return this.currentNews
      } finally {
        this.currentLoading = false
      }
    },
    updateReadInFeeds(newsId, value) {
      for (const topicId in this.feedsByTopic) {
        const item = this.feedsByTopic[topicId].items.find((n) => n.id === newsId)
        if (item) item.read = value
      }
    },
    async markRead(newsId) {
      await newsApi.markRead(newsId)
      if (this.currentNews?.id === newsId) this.currentNews.read = true
      this.updateReadInFeeds(newsId, true)
    },
    async unmarkRead(newsId) {
      await newsApi.unmarkRead(newsId)
      if (this.currentNews?.id === newsId) this.currentNews.read = false
      this.updateReadInFeeds(newsId, false)
    },
    async toggleRead(newsId) {
      if (this.currentNews?.id === newsId) {
        if (this.currentNews.read) await this.unmarkRead(newsId)
        else await this.markRead(newsId)
      }
    },
  },
})
