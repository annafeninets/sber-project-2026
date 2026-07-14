<script setup>
import { onMounted, computed, watch } from 'vue'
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

async function loadMore() {
  try {
    await news.loadFeed(topicId.value)
  } catch (e) {
    message.error('Не удалось загрузить новости')
  }
}

onMounted(async () => {
  if (topics.allTopics.length === 0) {
    try { await topics.load() } catch (_) {}
  }
  await loadMore()
})

watch(topicId, async () => {
  if (!feed.value.items.length) await loadMore()
})
</script>

<template>
  <AppLayout>
    <NSpace vertical size="large">
      <div>
        <NButton text @click="router.push('/')">← Все темы</NButton>
        <h2 style="margin: 8px 0 0;">{{ currentTopic?.name || 'Лента' }}</h2>
      </div>

      <NEmpty v-if="!feed.loading && !feed.error && feed.items.length === 0 && !feed.hasMore" description="Новостей нет" />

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