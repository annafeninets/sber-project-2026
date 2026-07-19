import { createRouter, createWebHistory } from 'vue-router'
import { useAuthStore } from '../stores/auth'

const routes = [
  { path: '/login', name: 'login', component: () => import('../views/LoginView.vue'), meta: { guest: true } },
  { path: '/register', name: 'register', component: () => import('../views/RegisterView.vue'), meta: { guest: true } },
  { path: '/', name: 'topics', component: () => import('../views/TopicsView.vue'), meta: { auth: true } },
  { path: '/topics/:topicId', name: 'feed', component: () => import('../views/FeedView.vue'), meta: { auth: true } },
  { path: '/news/:newsId', name: 'news', component: () => import('../views/NewsItemView.vue'), meta: { auth: true } },
  { path: '/stories', name: 'stories', component: () => import('../views/StoriesView.vue'), meta: { auth: true } },
  { path: '/stories/:storyId', name: 'story', component: () => import('../views/StoryView.vue'), meta: { auth: true } },
  { path: '/settings', name: 'settings', component: () => import('../views/SettingsView.vue'), meta: { auth: true } },
  { path: '/:pathMatch(.*)*', name: 'not-found', component: () => import('../views/NotFoundView.vue') },
]

const router = createRouter({
  history: createWebHistory(),
  routes,
})

router.beforeEach((to) => {
  const auth = useAuthStore()
  if (to.meta.auth && !auth.isAuthenticated) {
    return { name: 'login', query: { redirect: to.fullPath } }
  }
  if (to.meta.guest && auth.isAuthenticated) {
    return { name: 'topics' }
  }
})

export default router
