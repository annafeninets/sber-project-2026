<script setup>
import { useRouter } from 'vue-router'
import { NTag } from 'naive-ui'

const props = defineProps({ topic: { type: Object, required: true } })
const router = useRouter()
</script>

<template>
  <NTag
    size="small"
    round
    :bordered="false"
    color="#18a05808"
    style="cursor: pointer;"
    @click.stop="router.push(`/topics/${topic.id}`)"
  >
    {{ topic.name }}
  </NTag>
</template>