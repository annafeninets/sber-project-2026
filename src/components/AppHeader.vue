<script setup>
import { computed } from 'vue'
import { useRouter } from 'vue-router'
import { NLayoutHeader, NSpace, NButton, NText, useMessage } from 'naive-ui'
import ThemeToggle from './ThemeToggle.vue'
import { useAuthStore } from '../stores/auth'

const router = useRouter()
const message = useMessage()
const auth = useAuthStore()

const displayName = computed(() => auth.user?.displayName || auth.user?.email || 'Профиль')

async function handleLogout() {
  await auth.logout()
  message.success('Вы вышли')
  router.replace('/login')
}
</script>

<template>
  <NLayoutHeader bordered style="height: 64px; display: flex; align-items: center; padding: 0 24px;">
    <NSpace align="center" justify="space-between" style="width: 100%;">
      <RouterLink to="/" style="font-weight: 700; font-size: 20px; color: inherit; text-decoration: none;">
        AI Новости
      </RouterLink>
      <NSpace align="center">
        <NButton text @click="router.push('/')">Темы</NButton>
        <NButton text @click="router.push('/stories')">Сюжеты</NButton>
        <NText depth="3" style="font-size: 13px;">{{ displayName }}</NText>
        <NButton size="small" quaternary @click="router.push('/settings')">Настройки</NButton>
        <NButton size="small" quaternary @click="handleLogout">Выйти</NButton>
        <ThemeToggle />
      </NSpace>
    </NSpace>
  </NLayoutHeader>
</template>
