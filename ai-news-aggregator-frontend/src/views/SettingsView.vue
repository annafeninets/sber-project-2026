<script setup>
import { computed, onMounted, ref } from 'vue'
import { useRouter } from 'vue-router'
import {
  NAlert, NButton, NCard, NEmpty, NForm, NFormItem, NInput, NList, NListItem,
  NSelect, NSpace, NSpin, NTag, useMessage,
} from 'naive-ui'
import AppLayout from '../components/AppLayout.vue'
import { useAuthStore } from '../stores/auth'
import { useTopicsStore } from '../stores/topics'
import * as personalizationApi from '../api/personalization'

const auth = useAuthStore()
const topics = useTopicsStore()
const router = useRouter()
const message = useMessage()
const form = ref({ password: '', confirmation: '' })
const loading = ref(false)
const personalizationLoading = ref(true)
const selectedTopicId = ref(null)
const triggers = ref([])
const notifications = ref([])
const watchedTopicIds = computed(() => new Set(triggers.value.map((item) => item.topicId)))
const triggerOptions = computed(() => topics.allTopics
  .filter((topic) => !watchedTopicIds.value.has(topic.id))
  .map((topic) => ({ label: topic.name, value: topic.id })))

onMounted(async () => {
  try {
    if (topics.allTopics.length === 0) await topics.load()
    const [loadedTriggers, loadedNotifications] = await Promise.all([
      personalizationApi.listTriggers(),
      personalizationApi.listNotifications({ limit: 20 }),
    ])
    triggers.value = loadedTriggers
    notifications.value = loadedNotifications
  } catch (_) {
    message.error('Не удалось загрузить настройки персонализации')
  } finally {
    personalizationLoading.value = false
  }
})

async function addTrigger() {
  if (!selectedTopicId.value) return
  try {
    const created = await personalizationApi.createTrigger(selectedTopicId.value)
    triggers.value.push(created)
    selectedTopicId.value = null
    message.success('Уведомления по теме включены')
  } catch (error) {
    message.error(error.response?.data?.error?.message || 'Не удалось включить уведомления')
  }
}

async function removeTrigger(trigger) {
  try {
    await personalizationApi.removeTrigger(trigger.id)
    triggers.value = triggers.value.filter((item) => item.id !== trigger.id)
  } catch (_) {
    message.error('Не удалось удалить отслеживание')
  }
}

async function openNotification(notification) {
  try {
    await personalizationApi.clickNotification(notification.id)
    notification.read = true
    notification.clicked = true
  } catch (_) {
    // Navigation remains useful even when the analytics update fails.
  }
  router.push(`/stories/${notification.storyId}`)
}

function formatDate(value) {
  return new Date(value).toLocaleString('ru-RU', { dateStyle: 'short', timeStyle: 'short' })
}

async function submit() {
  if (form.value.password.length < 8) {
    message.error('Пароль минимум 8 символов')
    return
  }
  if (form.value.password !== form.value.confirmation) {
    message.error('Пароли не совпадают')
    return
  }
  loading.value = true
  try {
    await auth.changePassword(form.value.password)
    message.success('Пароль изменён. Войдите с новым паролем')
    router.replace('/login')
  } catch (error) {
    message.error(error.response?.data?.error?.message || 'Не удалось изменить пароль')
  } finally {
    loading.value = false
  }
}
</script>

<template>
  <AppLayout>
    <NSpace vertical size="large" style="max-width: 640px; margin: 0 auto;">
      <div>
        <h1 style="margin-bottom: 4px;">Настройки аккаунта</h1>
        <div style="color: var(--text-color-3);">Вы вошли как {{ auth.user?.email }}</div>
      </div>
      <NAlert type="info" title="После смены пароля">
        Все refresh-сессии будут отозваны, и потребуется войти заново.
      </NAlert>
      <NSpin v-if="personalizationLoading" />
      <template v-else>
        <NCard title="Что отслеживать">
          <NSpace vertical>
            <div style="color: var(--text-color-3);">
              Выберите темы, по важным обновлениям которых хотите получать уведомления.
            </div>
            <NSpace>
              <NSelect
                v-model:value="selectedTopicId"
                :options="triggerOptions"
                placeholder="Выберите тему"
                style="min-width: 280px;"
              />
              <NButton type="primary" :disabled="!selectedTopicId" @click="addTrigger">Отслеживать</NButton>
            </NSpace>
            <NEmpty v-if="triggers.length === 0" description="Отслеживаемых тем пока нет" />
            <NSpace v-else>
              <NTag v-for="trigger in triggers" :key="trigger.id" closable @close="removeTrigger(trigger)">
                {{ trigger.topicLabel }}
              </NTag>
            </NSpace>
          </NSpace>
        </NCard>

        <NCard title="Последние уведомления">
          <NEmpty v-if="notifications.length === 0" description="Новых уведомлений пока нет" />
          <NList v-else hoverable>
            <NListItem v-for="notification in notifications" :key="notification.id">
              <NSpace align="center" justify="space-between">
                <div>
                  <div :style="{ fontWeight: notification.read ? 400 : 700 }">{{ notification.message }}</div>
                  <small style="color: var(--text-color-3);">{{ formatDate(notification.createdAt) }}</small>
                </div>
                <NButton size="small" @click="openNotification(notification)">Открыть сюжет</NButton>
              </NSpace>
            </NListItem>
          </NList>
        </NCard>
      </template>
      <NCard title="Новый пароль">
        <NForm @submit.prevent="submit">
          <NFormItem label="Новый пароль">
            <NInput v-model:value="form.password" type="password" show-password-on="click" />
          </NFormItem>
          <NFormItem label="Повторите пароль">
            <NInput v-model:value="form.confirmation" type="password" show-password-on="click" />
          </NFormItem>
          <NButton type="primary" :loading="loading" @click="submit">Изменить пароль</NButton>
        </NForm>
      </NCard>
    </NSpace>
  </AppLayout>
</template>
