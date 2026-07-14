<script setup>
import { NSpin } from 'naive-ui'
import { useInfiniteScroll } from '../composables/useInfiniteScroll'

const props = defineProps({
  loading: { type: Boolean, default: false },
})

const emit = defineEmits(['reach-bottom'])

const { sentinel } = useInfiniteScroll(() => {
  if (!props.loading) emit('reach-bottom')
})
</script>

<template>
  <div ref="sentinel" style="height: 1px;"></div>
  <div v-if="loading" style="text-align: center; padding: 16px;">
    <NSpin />
  </div>
</template>