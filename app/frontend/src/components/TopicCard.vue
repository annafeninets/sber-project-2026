<script setup>
import { NCard, NButton, NSpace, NTag } from 'naive-ui'

const props = defineProps({
  topic: { type: Object, required: true },
})

const emit = defineEmits(['toggle-subscribe', 'delete'])
</script>

<template>
  <NCard hoverable>
    <NSpace align="center" justify="space-between">
      <NSpace align="center">
        <span style="font-weight: 600;">{{ topic.name }}</span>
        <NTag :type="topic.kind === 'user' ? 'info' : 'default'" size="small">
          {{ topic.kind === 'user' ? 'мой тег' : 'тема' }}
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