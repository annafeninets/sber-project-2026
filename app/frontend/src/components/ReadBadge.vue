<script setup>
import { NTag } from 'naive-ui'
defineProps({ read: { type: Boolean, default: false } })
</script>

<template>
  <NTag :type="read ? 'success' : 'warning'" size="small">
    {{ read ? 'Прочитано' : 'Новое' }}
  </NTag>
</template>