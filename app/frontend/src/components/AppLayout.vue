<script setup>
import { NLayout, NLayoutContent } from 'naive-ui'
import AppHeader from './AppHeader.vue'
</script>

<template>
  <NLayout position="absolute">
    <AppHeader />
    <NLayoutContent style="padding: 24px;">
      <slot />
    </NLayoutContent>
  </NLayout>
</template>