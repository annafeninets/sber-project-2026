import { defineStore } from 'pinia'
import * as topicsApi from '../api/topics'

export const useTopicsStore = defineStore('topics', {
  state: () => ({
    fixedTopics: [],
    userTopics: [],
    status: 'idle',
  }),
  getters: {
    allTopics: (state) => [...state.fixedTopics, ...state.userTopics],
    subscribedTopics(state) {
      return [...state.fixedTopics, ...state.userTopics].filter((t) => t.subscribed)
    },
  },
  actions: {
    async load() {
      this.status = 'loading'
      try {
        const topics = await topicsApi.list()
        this.fixedTopics = topics.filter((t) => t.kind === 'fixed')
        this.userTopics = topics.filter((t) => t.kind === 'user')
        this.status = 'idle'
      } catch (e) {
        this.status = 'error'
        throw e
      }
    },
    findInState(id) {
      return this.fixedTopics.find((t) => t.id === id) || this.userTopics.find((t) => t.id === id)
    },
    async subscribe(id) {
      await topicsApi.subscribe(id)
      const topic = this.findInState(id)
      if (topic) topic.subscribed = true
    },
    async unsubscribe(id) {
      await topicsApi.unsubscribe(id)
      const topic = this.findInState(id)
      if (topic) topic.subscribed = false
    },
    async createCustom(name) {
      const topic = await topicsApi.create({ name })
      this.userTopics.push(topic)
      return topic
    },
    async collect(id) {
      const result = await topicsApi.run(id)
      const topic = this.findInState(id)
      if (topic) {
        topic.collectionStatus = result.status
        topic.taskId = result.taskId
      }
      return result
    },
    async collectionStatus(taskId) {
      return topicsApi.job(taskId)
    },
    async deleteCustom(id) {
      await topicsApi.remove(id)
      this.userTopics = this.userTopics.filter((t) => t.id !== id)
    },
  },
})
