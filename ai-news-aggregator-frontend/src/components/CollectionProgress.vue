<script setup>
import { computed } from 'vue'
import { NAlert, NProgress, NSpace, NText } from 'naive-ui'

const props = defineProps({ job: { type: Object, required: true } })

const failed = computed(() => props.job.status === 'failure')
const finished = computed(() => props.job.status === 'success')
const percentage = computed(() => finished.value ? 100 : Number(props.job.progress || 0))
const phaseLabels = {
  queued: 'В очереди',
  starting: 'Запуск',
  discovering: 'Поиск источников',
  extracting: 'Загрузка статей',
  translating: 'Перевод на русский',
  processing_ai: 'Перевод и краткие содержания',
  summarizing_articles: 'Краткие содержания',
  saving: 'Сохранение',
  matching: 'Проверка темы',
  indexing: 'Смысловой индекс',
  clustering: 'Группировка сюжетов',
  summarizing_stories: 'Итоги сюжетов',
  complete: 'Готово',
  failed: 'Ошибка',
}
const phaseLabel = computed(() => phaseLabels[props.job.phase] || 'Обновление ленты')
</script>

<template>
  <NAlert v-if="failed" type="error" title="Не удалось обновить ленту">
    {{ job.error || 'Попробуйте запустить сбор ещё раз.' }}
  </NAlert>
  <NSpace v-else vertical size="small" class="collection-progress">
    <NSpace justify="space-between" align="center">
      <NText strong>{{ phaseLabel }}</NText>
      <NText depth="3">{{ percentage }}%</NText>
    </NSpace>
    <NProgress
      type="line"
      :percentage="percentage"
      :status="finished ? 'success' : 'default'"
      :show-indicator="false"
      processing
    />
    <NText depth="3" style="font-size: 13px;">{{ job.message }}</NText>
  </NSpace>
</template>

<style scoped>
.collection-progress {
  padding: 16px;
  border: 1px solid var(--border-color);
  border-radius: 10px;
  background: var(--card-color);
}
</style>
