<script setup>
import { computed, onMounted, ref } from 'vue'
import { NAlert, NEmpty, NInput, NSpace, NSpin, useMessage } from 'naive-ui'
import AppLayout from '../components/AppLayout.vue'
import StoryCard from '../components/StoryCard.vue'
import * as storiesApi from '../api/stories'

const message = useMessage()
const stories = ref([])
const loading = ref(true)
const query = ref('')
const filtered = computed(() => {
  const needle = query.value.trim().toLocaleLowerCase('ru-RU')
  if (!needle) return stories.value
  return stories.value.filter((story) => `${story.title} ${story.summary || ''}`.toLocaleLowerCase('ru-RU').includes(needle))
})

onMounted(async () => {
  try {
    const response = await storiesApi.list()
    stories.value = response.items
  } catch (_) {
    message.error('Не удалось загрузить сюжеты')
  } finally {
    loading.value = false
  }
})
</script>

<template>
  <AppLayout>
    <NSpace vertical size="large">
      <div>
        <h1 style="margin-bottom: 4px;">Новостные сюжеты</h1>
        <div style="color: var(--text-color-3);">Похожие публикации собраны вместе, чтобы не читать одно событие несколько раз.</div>
      </div>
      <NAlert type="info">
        Сюжеты отсортированы прежде всего по дате последней публикации, затем по числу независимых источников.
      </NAlert>
      <NInput v-model:value="query" clearable placeholder="Поиск по сюжетам" style="max-width: 420px;" />
      <div v-if="loading" style="text-align: center; padding: 48px;"><NSpin /></div>
      <NEmpty v-else-if="filtered.length === 0" description="Сюжетов пока нет. Обновите новости в выбранной теме." />
      <NSpace v-else vertical size="large">
        <StoryCard v-for="story in filtered" :key="story.id" :story="story" />
      </NSpace>
    </NSpace>
  </AppLayout>
</template>
