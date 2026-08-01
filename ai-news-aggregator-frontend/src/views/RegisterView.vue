<script setup>
import { ref } from 'vue'
import { useRouter } from 'vue-router'
import { NCard, NForm, NFormItem, NInput, NButton, NSpace, useMessage } from 'naive-ui'
import { useAuthStore } from '../stores/auth'

const router = useRouter()
const message = useMessage()
const auth = useAuthStore()

const form = ref({ email: '', password: '', passwordConfirm: '' })
const loading = ref(false)

async function handleSubmit() {
  if (form.value.password.length < 8) {
    message.error('Пароль минимум 8 символов')
    return
  }
  if (form.value.password !== form.value.passwordConfirm) {
    message.error('Пароли не совпадают')
    return
  }
  loading.value = true
  try {
    await auth.register(form.value.email.trim().toLowerCase(), form.value.password)
    message.success('Аккаунт создан — вы уже вошли')
    router.replace('/')
  } catch (e) {
    const msg = e.response?.data?.error?.message || 'Ошибка регистрации'
    message.error(msg)
  } finally {
    loading.value = false
  }
}
</script>

<template>
  <div style="max-width: 420px; margin: 64px auto;">
    <NCard title="Регистрация">
      <NForm @submit.prevent="handleSubmit">
        <NFormItem label="Email">
          <NInput v-model:value="form.email" type="text" autocomplete="email" placeholder="you@example.com" />
        </NFormItem>
        <NFormItem label="Пароль">
          <NInput v-model:value="form.password" type="password" autocomplete="new-password" show-password-on="click" placeholder="минимум 8 символов" />
        </NFormItem>
        <NFormItem label="Повторите пароль">
          <NInput v-model:value="form.passwordConfirm" type="password" autocomplete="new-password" show-password-on="click" placeholder="тот же пароль ещё раз" />
        </NFormItem>
        <NSpace vertical>
          <NButton type="primary" block :loading="loading" @click="handleSubmit">Зарегистрироваться</NButton>
          <NButton text @click="router.push('/login')">Уже есть аккаунт? Войти</NButton>
        </NSpace>
      </NForm>
    </NCard>
  </div>
</template>
