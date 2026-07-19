<script setup>
import { ref } from 'vue'
import { useRouter } from 'vue-router'
import { NAlert, NButton, NCard, NForm, NFormItem, NInput, NSpace, useMessage } from 'naive-ui'
import AppLayout from '../components/AppLayout.vue'
import { useAuthStore } from '../stores/auth'

const auth = useAuthStore()
const router = useRouter()
const message = useMessage()
const form = ref({ password: '', confirmation: '' })
const loading = ref(false)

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
