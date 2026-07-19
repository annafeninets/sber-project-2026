<script setup>
import { onMounted, ref } from 'vue'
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

onMounted(async () => {
  try {
    story.value = await storiesApi.get(route.params.storyId)
  } catch (error) {
    if (error.response?.status === 404) router.replace('/404')
    else message.error('Не удалось открыть сюжет')
  } finally {
    loading.value = false
  }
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
      <h2 style="margin-bottom: 0;">Публикации по этому событию</h2>
      <NEmpty v-if="story.articles.length === 0" description="Нет доступных публикаций" />
      <NewsCard v-for="article in story.articles" v-else :key="article.id" :news="article" />
    </NSpace>
  </AppLayout>
</template>
