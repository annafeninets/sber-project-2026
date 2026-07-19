<script setup>
import { onBeforeUnmount, onMounted, computed, ref, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { NSpace, NEmpty, NButton, NSpin, useMessage } from 'naive-ui'
import AppLayout from '../components/AppLayout.vue'
import NewsCard from '../components/NewsCard.vue'
import InfiniteScrollSentinel from '../components/InfiniteScrollSentinel.vue'
import { useNewsStore } from '../stores/news'
import { useTopicsStore } from '../stores/topics'

const route = useRoute()
const router = useRouter()
const message = useMessage()
const news = useNewsStore()
const topics = useTopicsStore()

const topicId = computed(() => route.params.topicId)
const feed = computed(() => news.feedsByTopic[topicId.value] || { items: [], hasMore: true, loading: false, error: false })

const currentTopic = computed(() => topics.allTopics.find((t) => t.id === topicId.value))
const waitingForNews = ref(false)
let pollingCancelled = false

function delay(milliseconds) {
  return new Promise((resolve) => setTimeout(resolve, milliseconds))
}

async function loadMore() {
  try {
    await news.loadFeed(topicId.value)
  } catch (e) {
    message.error('Не удалось загрузить новости')
  }
}

async function waitForNews({ startCollection = false } = {}) {
  if (waitingForNews.value) return
  waitingForNews.value = true
  try {
    let taskId = currentTopic.value?.taskId
    if (startCollection) {
      const collection = await topics.collect(topicId.value)
      taskId = collection.taskId
    }
    for (let attempt = 0; attempt < 60 && !pollingCancelled; attempt += 1) {
      if (attempt > 0) await delay(5000)
      if (pollingCancelled) break
      const refreshed = await news.refreshFeed(topicId.value)
      if (refreshed.items.length > 0) break
      if (taskId) {
        const job = await topics.collectionStatus(taskId)
        if (job.status === 'failure') throw new Error(job.error || 'Collection failed')
        if (job.status === 'success') break
      }
    }
  } catch (e) {
    message.error('Не удалось запустить сбор новостей')
  } finally {
    waitingForNews.value = false
  }
}

onMounted(async () => {
  if (topics.allTopics.length === 0) {
    try { await topics.load() } catch (_) {}
  }
  await loadMore()
  if (feed.value.items.length === 0) await waitForNews({ startCollection: true })
})

watch(topicId, async () => {
  if (!feed.value.items.length) {
    await loadMore()
    if (feed.value.items.length === 0) await waitForNews({ startCollection: true })
  }
})

onBeforeUnmount(() => {
  pollingCancelled = true
})
</script>

<template>
  <AppLayout>
    <NSpace vertical size="large">
      <div>
        <NButton text @click="router.push('/')">← Все темы</NButton>
        <h2 style="margin: 8px 0 0;">{{ currentTopic?.name || 'Лента' }}</h2>
      </div>

      <NEmpty
        v-if="!feed.error && feed.items.length === 0"
        :description="waitingForNews ? 'Собираем и переводим новости…' : 'По теме пока ничего не найдено'"
      >
        <template #extra>
          <NSpin v-if="waitingForNews" size="small" />
          <NButton v-else @click="waitForNews({ startCollection: true })">Искать новости</NButton>
        </template>
      </NEmpty>

      <NSpace vertical v-else>
        <NewsCard v-for="item in feed.items" :key="item.id" :news="item" />
      </NSpace>

      <div v-if="feed.error" style="text-align: center;">
        <NButton @click="loadMore">Повторить</NButton>
      </div>

      <InfiniteScrollSentinel :loading="feed.loading" @reach-bottom="loadMore" />

      <div v-if="!feed.hasMore && feed.items.length > 0" style="text-align: center; color: var(--text-color-3); padding: 16px;">
        Больше нет
      </div>
    </NSpace>
  </AppLayout>
</template>
