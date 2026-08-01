<script setup>
import { ref } from 'vue'
import { useRouter, useRoute } from 'vue-router'
import { NCard, NForm, NFormItem, NInput, NButton, NSpace, useMessage } from 'naive-ui'
import { useAuthStore } from '../stores/auth'

const router = useRouter()
const route = useRoute()
const message = useMessage()
const auth = useAuthStore()

const form = ref({ email: '', password: '' })
const loading = ref(false)

async function handleSubmit() {
  loading.value = true
  try {
    await auth.login(form.value.email.trim().toLowerCase(), form.value.password)
    message.success('Вход выполнен')
    const redirect = route.query.redirect || '/'
    router.replace(redirect)
  } catch (e) {
    const msg = e.response?.data?.error?.message || 'Неверный email или пароль'
    message.error(msg)
  } finally {
    loading.value = false
  }
}
</script>

<template>
  <div style="max-width: 420px; margin: 64px auto;">
    <NCard title="Вход">
      <NForm @submit.prevent="handleSubmit">
        <NFormItem label="Email">
          <NInput v-model:value="form.email" type="text" autocomplete="email" placeholder="you@example.com" />
        </NFormItem>
        <NFormItem label="Пароль">
          <NInput v-model:value="form.password" type="password" autocomplete="current-password" show-password-on="click" />
        </NFormItem>
        <NSpace vertical>
          <NButton type="primary" block :loading="loading" @click="handleSubmit">Войти</NButton>
          <NButton text @click="router.push('/register')">Нет аккаунта? Зарегистрироваться</NButton>
        </NSpace>
      </NForm>
    </NCard>
  </div>
</template>
