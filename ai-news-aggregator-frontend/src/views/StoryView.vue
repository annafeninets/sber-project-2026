<script setup>
import { onBeforeUnmount, onMounted, ref } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { NAlert, NButton, NEmpty, NSpace, NSpin, NTag, useMessage } from 'naive-ui'
import AppLayout from '../components/AppLayout.vue'
import NewsCard from '../components/NewsCard.vue'
import * as storiesApi from '../api/stories'

const route = useRoute()
const router = useRouter()
const message = useMessage()
const story = ref(null)
const loading = ref(true)
const action = ref(null)
const viewStartedAt = Date.now()
let maxScrollDepth = 0
let readMarked = false

async function loadAction() {
  try {
    action.value = await storiesApi.getAction(route.params.storyId)
    action.value = await storiesApi.updateAction(route.params.storyId, { opened: true })
  } catch (_) {
    // Engagement tracking is best-effort and must never block the article.
  }
}

function measureScroll() {
  const root = document.documentElement
  const scrollable = Math.max(root.scrollHeight - window.innerHeight, 1)
  maxScrollDepth = Math.max(maxScrollDepth, Math.min(window.scrollY / scrollable, 1))
  if (maxScrollDepth >= 0.85 && !readMarked) {
    readMarked = true
    void storiesApi.markRead(route.params.storyId).catch(() => {
      readMarked = false
    })
  }
}

async function toggleSignal(field) {
  if (!action.value) return
  const payload = { [field]: !action.value[field] }
  if (field === 'liked' && payload.liked) payload.disliked = false
  if (field === 'disliked' && payload.disliked) payload.liked = false
  try {
    action.value = await storiesApi.updateAction(route.params.storyId, payload)
  } catch (_) {
    message.error('Не удалось сохранить оценку')
  }
}

onMounted(async () => {
  try {
    story.value = await storiesApi.get(route.params.storyId)
    await loadAction()
    window.addEventListener('scroll', measureScroll, { passive: true })
  } catch (error) {
    if (error.response?.status === 404) router.replace('/404')
    else message.error('Не удалось открыть сюжет')
  } finally {
    loading.value = false
  }
})

onBeforeUnmount(() => {
  window.removeEventListener('scroll', measureScroll)
  const readTimeSeconds = Math.max(0, Math.round((Date.now() - viewStartedAt) / 1000))
  void storiesApi.updateAction(route.params.storyId, {
    readTimeSeconds,
    scrollDepth: maxScrollDepth,
  }).catch(() => {})
})
</script>

<template>
  <AppLayout>
    <div v-if="loading" style="text-align: center; padding: 48px;"><NSpin /></div>
    <NSpace v-else-if="story" vertical size="large">
      <NButton text @click="router.push('/stories')">← Все сюжеты</NButton>
      <NSpace align="center">
        <NTag type="info">{{ story.articleCount }} публикаций</NTag>
        <NTag>{{ story.sourceCount }} источников</NTag>
        <NTag v-if="story.importanceScore >= 0.45" type="warning">важный сюжет</NTag>
      </NSpace>
      <h1 style="margin: 0;">{{ story.title }}</h1>
      <NAlert v-if="story.summaryReady" type="success" title="Краткий итог AI-редактора">
        <div style="white-space: pre-line; line-height: 1.65;">{{ story.summary }}</div>
      </NAlert>
      <NAlert v-else type="info">Краткий итог появится после следующей полной обработки темы.</NAlert>
      <NSpace v-if="action" align="center">
        <NButton :type="action.liked ? 'success' : 'default'" @click="toggleSignal('liked')">
          Полезно
        </NButton>
        <NButton :type="action.disliked ? 'error' : 'default'" @click="toggleSignal('disliked')">
          Неинтересно
        </NButton>
        <NButton :type="action.bookmarked ? 'primary' : 'default'" @click="toggleSignal('bookmarked')">
          {{ action.bookmarked ? 'В закладках' : 'Сохранить' }}
        </NButton>
        <span style="color: var(--text-color-3); font-size: 13px;">
          Персональный интерес: {{ action.interestScore }}
        </span>
      </NSpace>
      <h2 style="margin-bottom: 0;">Публикации по этому событию</h2>
      <NEmpty v-if="story.articles.length === 0" description="Нет доступных публикаций" />
      <NewsCard v-for="article in story.articles" v-else :key="article.id" :news="article" />
    </NSpace>
  </AppLayout>
</template>
