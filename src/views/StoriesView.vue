<script setup>
import { computed, onMounted, ref } from 'vue'
import { NAlert, NEmpty, NInput, NSpace, NSpin, useMessage } from 'naive-ui'
import AppLayout from '../components/AppLayout.vue'
import StoryCard from '../components/StoryCard.vue'
import * as storiesApi from '../api/stories'
import * as personalizationApi from '../api/personalization'

const message = useMessage()
const stories = ref([])
const digest = ref(null)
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
    try {
      digest.value = await loadLatestDigest()
    } catch (_) {
      // A digest is optional; its failure must not hide the stories feed.
    }
  } catch (_) {
    message.error('Не удалось загрузить сюжеты')
  } finally {
    loading.value = false
  }
})

async function loadLatestDigest() {
  for (const type of ['morning', 'evening', 'ai_weekly', 'politics_daily', 'economy_daily']) {
    try {
      return await personalizationApi.latestDigest(type)
    } catch (error) {
      if (error.response?.status !== 404) throw error
    }
  }
  return null
}
</script>

<template>
  <AppLayout>
    <NSpace vertical size="large">
      <div>
        <h1 style="margin-bottom: 4px;">Новостные сюжеты</h1>
        <div style="color: var(--text-color-3);">Похожие публикации собраны вместе, чтобы не читать одно событие несколько раз.</div>
      </div>
      <NAlert v-if="digest" type="success" :title="digest.title">
        В дайджесте {{ digest.stories.length }} важных сюжетов. Они доступны в общей ленте ниже.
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
