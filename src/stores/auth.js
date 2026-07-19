import { defineStore } from 'pinia'
import * as authApi from '../api/auth'

const ACCESS_KEY = 'news_access_token'

export const useAuthStore = defineStore('auth', {
  state: () => ({
    user: null,
    accessToken: localStorage.getItem(ACCESS_KEY) || null,
    status: 'idle',
  }),
  getters: {
    isAuthenticated: (state) => !!state.accessToken,
  },
  actions: {
    init() {
      if (this.accessToken) {
        this.fetchMe().catch(() => {
          this.logout()
        })
      }
    },
    async login(email, password) {
      this.status = 'loading'
      try {
        const { accessToken } = await authApi.login({ email, password })
        this.accessToken = accessToken
        localStorage.setItem(ACCESS_KEY, accessToken)
        await this.fetchMe()
        this.status = 'idle'
      } catch (e) {
        this.status = 'error'
        throw e
      }
    },
    async register(email, password) {
      this.status = 'loading'
      try {
        const { accessToken, user } = await authApi.register({ email, password })
        this.accessToken = accessToken
        this.user = user
        localStorage.setItem(ACCESS_KEY, accessToken)
        this.status = 'idle'
      } catch (e) {
        this.status = 'error'
        throw e
      }
    },
    async fetchMe() {
      const user = await authApi.me()
      this.user = user
      return user
    },
    async doRefresh() {
      const { accessToken } = await authApi.refresh()
      this.accessToken = accessToken
      localStorage.setItem(ACCESS_KEY, accessToken)
      return accessToken
    },
    async logout() {
      try {
        await authApi.logout()
      } catch (_) {}
      this.user = null
      this.accessToken = null
      localStorage.removeItem(ACCESS_KEY)
    },
    async changePassword(newPassword) {
      await authApi.changePassword(newPassword)
      await this.logout()
    },
    clearSession() {
      this.user = null
      this.accessToken = null
      localStorage.removeItem(ACCESS_KEY)
    },
  },
})
