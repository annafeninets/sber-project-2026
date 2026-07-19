<script setup>
import { NLayout, NLayoutContent } from 'naive-ui'
import AppHeader from './AppHeader.vue'
</script>

<template>
  <NLayout position="absolute">
    <AppHeader />
    <NLayoutContent style="padding: 24px;">
      <main style="max-width: 1180px; margin: 0 auto;">
        <slot />
      </main>
    </NLayoutContent>
  </NLayout>
</template>
