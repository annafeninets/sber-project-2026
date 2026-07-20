<script setup>
import { useRouter } from 'vue-router'
import { NButton, NResult } from 'naive-ui'
const router = useRouter()
</script>

<template>
  <NResult status="404" title="404" description="Страница не найдена">
    <template #footer>
      <NButton type="primary" @click="router.replace('/')">На главную</NButton>
    </template>
  </NResult>
</template>