<script setup>
import { NLayoutHeader, NSpace } from 'naive-ui'
import ThemeToggle from './ThemeToggle.vue'
</script>

<template>
  <NLayoutHeader bordered style="height: 64px; display: flex; align-items: center; padding: 0 24px;">
    <NSpace align="center" justify="space-between" style="width: 100%;">
      <RouterLink to="/" style="font-weight: 700; font-size: 20px; color: inherit; text-decoration: none;">
        Новости
      </RouterLink>
      <NSpace align="center">
        <ThemeToggle />
      </NSpace>
    </NSpace>
  </NLayoutHeader>
</template>