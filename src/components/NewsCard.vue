<script setup>
import { useRouter } from 'vue-router'
import { NCard, NSpace, NTag } from 'naive-ui'
import ReadBadge from './ReadBadge.vue'
import TopicChip from './TopicChip.vue'

const props = defineProps({ news: { type: Object, required: true } })
const router = useRouter()

function formatDate(iso) {
  if (!iso) return ''
  return new Date(iso).toLocaleString('ru-RU', { day: 'numeric', month: 'long', hour: '2-digit', minute: '2-digit' })
}
</script>

<template>
  <NCard hoverable @click="router.push(`/news/${news.id}`)">
    <template #cover v-if="news.coverUrl">
      <img :src="news.coverUrl" alt="" style="width: 100%; max-height: 220px; object-fit: cover;" />
    </template>
    <NSpace vertical size="small">
      <NSpace align="center">
        <TopicChip v-if="news.topic" :topic="news.topic" />
        <ReadBadge :read="news.read" />
        <NTag v-if="news.importanceScore >= 0.45" type="warning" size="small">важное</NTag>
        <NTag v-if="news.summaryGeneratedBy === 'ai'" type="success" size="small">AI-кратко</NTag>
      </NSpace>
      <h3 style="margin: 0;">{{ news.title }}</h3>
      <p style="margin: 0; color: var(--text-color-3);">{{ news.summary }}</p>
      <NSpace align="center" justify="space-between">
        <span style="font-size: 12px; color: var(--text-color-3);">{{ formatDate(news.publishedAt) }}</span>
        <span v-if="news.source" style="font-size: 12px; color: var(--text-color-3);">{{ news.source }}</span>
      </NSpace>
      <a
        :href="news.sourceUrl"
        target="_blank"
        rel="noopener noreferrer"
        style="width: fit-content;"
        @click.stop
      >
        Открыть оригинал ↗
      </a>
    </NSpace>
  </NCard>
</template>
