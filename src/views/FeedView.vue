<script setup>
import { onBeforeUnmount, onMounted, computed, ref, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import {
  NSpace, NEmpty, NButton, NSpin, NInput, NSelect, NCheckbox, NDatePicker, NCard, NAlert, useMessage,
} from 'naive-ui'
import AppLayout from '../components/AppLayout.vue'
import NewsCard from '../components/NewsCard.vue'
import InfiniteScrollSentinel from '../components/InfiniteScrollSentinel.vue'
import CollectionProgress from '../components/CollectionProgress.vue'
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
const backgroundAiRunning = ref(false)
const sources = ref([])
const filters = ref({ q: '', source: null, sort: 'newest', importantOnly: false, dateRange: null })
let pollingCancelled = false
const currentJob = computed(() => topics.jobsByTopic[topicId.value])
const sourceOptions = computed(() => sources.value.map((source) => ({ label: source, value: source })))
const sortOptions = [
  { label: 'Сначала свежие', value: 'newest' },
  { label: 'Сначала важные', value: 'important' },
]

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

async function followAiUpdates(id, initialIds, taskIds) {
  backgroundAiRunning.value = true
  try {
    for (let attempt = 0; attempt < 120 && !pollingCancelled && topicId.value === id; attempt += 1) {
      await delay(2000)
      try {
        await news.syncLatest(id, apiFilters())
      } catch (_) {
        continue
      }
      if (taskIds.length > 0) {
        try {
          const statuses = await Promise.all(taskIds.map((taskId) => topics.collectionStatus(taskId)))
          if (statuses.every((status) => ['success', 'failure', 'cancelled'].includes(status.status))) break
        } catch (_) {}
      }
    }
  } finally {
    const newCount = (news.feedsByTopic[id]?.items || []).filter((item) => !initialIds.has(item.id)).length
    backgroundAiRunning.value = false
    if (!pollingCancelled && newCount > 0) {
      try { sources.value = await topics.sources(id) } catch (_) {}
      message.success(`Перевод готов: добавлено публикаций — ${newCount}`)
    }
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
    let completed = false
    for (let attempt = 0; attempt < 180 && !pollingCancelled; attempt += 1) {
      if (attempt > 0) await delay(attempt < 20 ? 1000 : 2000)
      if (pollingCancelled) break
      if (taskId) {
        const job = await topics.collectionStatus(taskId)
        if (attempt > 0) {
          try { await news.syncLatest(topicId.value, apiFilters()) } catch (_) {}
        }
        if (job.status === 'failure') throw new Error(job.error || 'Collection failed')
        if (job.status === 'success') {
          await applyFilters()
          sources.value = await topics.sources(topicId.value)
          const pendingAi = Number(job.result?.pending_ai_articles || 0)
          if (pendingAi > 0) {
            const initialIds = new Set(feed.value.items.map((item) => item.id))
            message.success('Поиск завершён. Переводы будут добавляться в ленту по готовности.')
            void followAiUpdates(topicId.value, initialIds, job.result?.ai_task_ids || [])
          } else {
            message.success(`Лента обновлена: найдено ${job.result?.matched_articles || 0} публикаций`)
          }
          completed = true
          break
        }
      }
    }
    if (!completed && !pollingCancelled) {
      throw new Error('Сбор продолжается дольше ожидаемого. Можно вернуться в ленту позже — уже найденные новости сохраняются.')
    }
  } catch (e) {
    message.error(e?.message || 'Не удалось запустить сбор новостей')
  } finally {
    waitingForNews.value = false
  }
}

function apiFilters() {
  const [from, to] = filters.value.dateRange || []
  return {
    q: filters.value.q.trim() || undefined,
    source: filters.value.source || undefined,
    sort: filters.value.sort,
    importantOnly: filters.value.importantOnly || undefined,
    dateFrom: from ? new Date(from).toISOString() : undefined,
    dateTo: to ? new Date(to + 24 * 60 * 60 * 1000 - 1).toISOString() : undefined,
  }
}

async function applyFilters() {
  try {
    await news.refreshFeed(topicId.value, apiFilters())
  } catch (_) {
    message.error('Не удалось применить фильтры')
  }
}

async function resetFilters() {
  filters.value = { q: '', source: null, sort: 'newest', importantOnly: false, dateRange: null }
  await applyFilters()
}

onMounted(async () => {
  if (topics.allTopics.length === 0) {
    try { await topics.load() } catch (_) {}
  }
  await loadMore()
  try { sources.value = await topics.sources(topicId.value) } catch (_) {}
})

watch(topicId, async () => {
  if (!feed.value.items.length) {
    await loadMore()
    try { sources.value = await topics.sources(topicId.value) } catch (_) {}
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
        <NSpace align="center" justify="space-between">
          <h2 style="margin: 8px 0 0;">{{ currentTopic?.name || 'Лента' }}</h2>
          <NButton type="primary" :loading="waitingForNews" @click="waitForNews({ startCollection: true })">
            Обновить новости
          </NButton>
        </NSpace>
      </div>

      <CollectionProgress v-if="currentJob && !['success'].includes(currentJob.status)" :job="currentJob" />
      <NAlert v-else-if="backgroundAiRunning" type="info" title="Переводим найденные публикации">
        Можно продолжать пользоваться сайтом — готовые новости будут появляться в ленте автоматически.
      </NAlert>

      <NCard size="small" title="Поиск и фильтры">
        <NSpace align="center" :wrap="true">
          <NInput v-model:value="filters.q" clearable placeholder="Поиск по заголовку и тексту" style="width: 280px;" @keyup.enter="applyFilters" />
          <NSelect v-model:value="filters.source" clearable :options="sourceOptions" placeholder="Источник" style="width: 210px;" />
          <NDatePicker v-model:value="filters.dateRange" type="daterange" clearable />
          <NSelect v-model:value="filters.sort" :options="sortOptions" style="width: 180px;" />
          <NCheckbox v-model:checked="filters.importantOnly">Только важные</NCheckbox>
          <NButton type="primary" secondary @click="applyFilters">Применить</NButton>
          <NButton quaternary @click="resetFilters">Сбросить</NButton>
        </NSpace>
      </NCard>

      <NEmpty
        v-if="!feed.error && feed.items.length === 0"
        :description="waitingForNews || backgroundAiRunning ? 'Новые публикации появятся здесь сразу после обработки каждого пакета…' : 'Ничего не найдено. Измените фильтры или запустите ручное обновление.'"
      >
        <template #extra>
          <NSpin v-if="waitingForNews || backgroundAiRunning" size="small" />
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
