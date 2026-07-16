<script setup>
import { NSwitch } from 'naive-ui'
import { useTheme } from '../composables/useTheme'

const { theme, toggle } = useTheme()
</script>

<template>
  <NSwitch
    :value="theme === 'dark'"
    @update:value="toggle"
    size="large"
  >
    <template #checked>🌙</template>
    <template #unchecked>☀️</template>
  </NSwitch>
</template>