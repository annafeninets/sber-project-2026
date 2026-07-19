<script setup>
import { onMounted, onBeforeUnmount, ref, computed } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { NSpace, NButton, NSpin, NAlert, NTag, useMessage } from 'naive-ui'
import AppLayout from '../components/AppLayout.vue'
import ReadBadge from '../components/ReadBadge.vue'
import TopicChip from '../components/TopicChip.vue'
import { useNewsStore } from '../stores/news'
import { useReadStatus } from '../composables/useReadStatus'

const route = useRoute()
const router = useRouter()
const message = useMessage()
const news = useNewsStore()
const { markOnReachBottom, toggle } = useReadStatus()

const newsId = computed(() => route.params.newsId)
const sentinel = ref(null)
let observer = null

async function loadCurrent() {
  try {
    await news.loadNews(newsId.value)
  } catch (e) {
    if (e.response?.status === 404) {
      router.replace('/404')
    } else {
      message.error('Не удалось загрузить новость')
    }
  }
}

onMounted(async () => {
  await loadCurrent()
  if (sentinel.value) {
    observer = new IntersectionObserver(
      (entries) => {
        if (entries[0].isIntersecting) markOnReachBottom(newsId.value)
      },
      { rootMargin: '0px' }
    )
    observer.observe(sentinel.value)
  }
})

onBeforeUnmount(() => {
  if (observer) observer.disconnect()
})

function formatDate(iso) {
  if (!iso) return ''
  return new Date(iso).toLocaleDateString('ru-RU', { day: 'numeric', month: 'long', year: 'numeric', hour: '2-digit', minute: '2-digit' })
}
</script>

<template>
  <AppLayout>
    <div v-if="news.currentLoading" style="text-align: center; padding: 48px;"><NSpin /></div>

    <NSpace v-else-if="news.currentNews" vertical size="large">
      <NButton text @click="router.back()">← Назад</NButton>

      <NSpace align="center">
        <TopicChip v-if="news.currentNews.topic" :topic="news.currentNews.topic" />
        <ReadBadge :read="news.currentNews.read" />
        <NTag v-if="news.currentNews.translated" type="info" size="small">
          переведено с {{ news.currentNews.originalLanguage }}
        </NTag>
        <NTag v-if="news.currentNews.importanceScore >= 0.45" type="warning" size="small">важное</NTag>
      </NSpace>

      <img
        v-if="news.currentNews.coverUrl"
        :src="news.currentNews.coverUrl"
        alt=""
        style="width: 100%; max-height: 420px; object-fit: cover; border-radius: 8px;"
      />

      <h1 style="margin: 0;">{{ news.currentNews.title }}</h1>

      <NSpace align="center" justify="space-between">
        <span style="color: var(--text-color-3); font-size: 13px;">
          {{ formatDate(news.currentNews.publishedAt) }}
        </span>
        <span v-if="news.currentNews.source" style="color: var(--text-color-3); font-size: 13px;">
          {{ news.currentNews.source }}
        </span>
      </NSpace>

      <NAlert type="success" :title="news.currentNews.summaryGeneratedBy === 'ai' ? 'Кратко — AI-редактор' : 'Кратко'">
        {{ news.currentNews.summary }}
      </NAlert>

      <article>
        <p v-for="(para, i) in news.currentNews.body" :key="i" style="line-height: 1.7;">
          {{ para }}
        </p>
      </article>

      <NSpace>
        <NButton
          tag="a"
          type="primary"
          :href="news.currentNews.sourceUrl"
          target="_blank"
          rel="noopener noreferrer"
        >
          Открыть оригинал ↗
        </NButton>
        <NButton
          size="small"
          :type="news.currentNews.read ? 'warning' : 'success'"
          @click="toggle(newsId)"
        >
          {{ news.currentNews.read ? 'Снять отметку' : 'Отметить прочитанным' }}
        </NButton>
      </NSpace>

      <div ref="sentinel" style="height: 1px;"></div>
    </NSpace>
  </AppLayout>
</template>
