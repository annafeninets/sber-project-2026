<script setup>
import { NCard, NButton, NSpace, NTag } from 'naive-ui'

const props = defineProps({
  topic: { type: Object, required: true },
})

const emit = defineEmits(['toggle-subscribe', 'delete'])

function formatDate(value) {
  if (!value) return 'ещё не обновлялась'
  return new Date(value).toLocaleString('ru-RU', { day: 'numeric', month: 'short', hour: '2-digit', minute: '2-digit' })
}
</script>

<template>
  <NCard hoverable>
    <NSpace align="center" justify="space-between">
      <NSpace align="center">
        <NSpace vertical :size="2">
          <span style="font-weight: 600;">{{ topic.name }}</span>
          <span style="font-size: 12px; color: var(--text-color-3);">Обновление: {{ formatDate(topic.lastRunAt) }}</span>
        </NSpace>
        <NTag :type="topic.kind === 'user' ? 'info' : 'default'" size="small">
          {{ topic.kind === 'user' ? 'моя тема' : 'стартовая тема' }}
        </NTag>
      </NSpace>
      <NSpace align="center">
        <NButton
          size="small"
          :type="topic.subscribed ? 'error' : 'primary'"
          ghost
          @click="emit('toggle-subscribe', topic)"
        >
          {{ topic.subscribed ? 'Отписаться' : 'Подписаться' }}
        </NButton>
        <NButton
          v-if="topic.kind === 'user'"
          size="small"
          quaternary
          type="error"
          @click="emit('delete', topic)"
        >
          Удалить
        </NButton>
        <NButton
          v-if="topic.subscribed"
          size="small"
          text
          @click="$router.push(`/topics/${topic.id}`)"
        >
          Открыть ленту →
        </NButton>
      </NSpace>
    </NSpace>
  </NCard>
</template>
