<script setup>
import { useRouter } from 'vue-router'
import { NCard, NSpace, NTag, NText } from 'naive-ui'

defineProps({ story: { type: Object, required: true } })
const router = useRouter()

function formatDate(value) {
  return value ? new Date(value).toLocaleString('ru-RU', { day: 'numeric', month: 'long', hour: '2-digit', minute: '2-digit' }) : ''
}
</script>

<template>
  <NCard hoverable @click="router.push(`/stories/${story.id}`)">
    <NSpace vertical size="small">
      <NSpace align="center">
        <NTag type="info" size="small">{{ story.articleCount }} публикаций</NTag>
        <NTag size="small">{{ story.sourceCount }} источников</NTag>
        <NTag v-if="story.importanceScore >= 0.45" type="warning" size="small">важный сюжет</NTag>
      </NSpace>
      <h2 style="margin: 0; font-size: 20px;">{{ story.title }}</h2>
      <NText v-if="story.summaryReady" depth="3" class="story-summary">{{ story.summary }}</NText>
      <NText v-else depth="3">AI-краткое содержание появится после обработки сюжета.</NText>
      <NSpace justify="space-between">
        <NText depth="3" style="font-size: 12px;">{{ formatDate(story.publishedAt) }}</NText>
        <NText depth="3" style="font-size: 12px;">Открыть сюжет →</NText>
      </NSpace>
    </NSpace>
  </NCard>
</template>

<style scoped>
.story-summary {
  display: -webkit-box;
  -webkit-line-clamp: 4;
  -webkit-box-orient: vertical;
  overflow: hidden;
  white-space: pre-line;
}
</style>
