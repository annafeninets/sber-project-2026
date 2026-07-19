<script setup>
import { onMounted, ref } from 'vue'
import { useRouter } from 'vue-router'
import {
  NSpace, NButton, NInput, NCard, NGrid, NGridItem, NEmpty, NSpin, NAlert, NText, useMessage, useDialog,
} from 'naive-ui'
import AppLayout from '../components/AppLayout.vue'
import TopicCard from '../components/TopicCard.vue'
import { useTopicsStore } from '../stores/topics'

const router = useRouter()
const message = useMessage()
const dialog = useDialog()
const topics = useTopicsStore()

const newTagName = ref('')
const creating = ref(false)

onMounted(async () => {
  try {
    await topics.load()
  } catch (e) {
    message.error('Не удалось загрузить темы')
  }
})

async function toggleSubscribe(topic) {
  try {
    if (topic.subscribed) {
      await topics.unsubscribe(topic.id)
    } else {
      await topics.subscribe(topic.id)
    }
  } catch (e) {
    message.error('Действие не удалось')
  }
}

async function createTag() {
  const name = newTagName.value.trim()
  if (name.length < 2 || name.length > 40) {
    message.warning('Имя темы: 2–40 символов')
    return
  }
  creating.value = true
  try {
    const topic = await topics.createCustom(name)
    newTagName.value = ''
    message.success('Тема добавлена. Запустите обновление ленты вручную')
    router.push(`/topics/${topic.id}`)
  } catch (e) {
    const msg = e.response?.data?.error?.message || 'Не удалось создать тему'
    message.error(msg)
  } finally {
    creating.value = false
  }
}

function confirmDelete(topic) {
  dialog.warning({
    title: 'Удалить тему?',
    content: `Тема «${topic.name}» будет удалена.`,
    positiveText: 'Удалить',
    negativeText: 'Отмена',
    onPositiveClick: async () => {
      try {
        await topics.deleteCustom(topic.id)
        message.success('Тема удалена')
      } catch (e) {
        const msg = e.response?.data?.error?.message || 'Не удалось удалить'
        message.error(msg)
      }
    },
  })
}
</script>

<template>
  <AppLayout>
    <NSpace vertical size="large">
      <NCard>
        <NSpace vertical size="small">
          <NText style="font-size: 24px; font-weight: 700;">Соберите свою новостную ленту</NText>
          <NText depth="3">
            Выберите готовые темы или создайте свою. Новости обновляются только по вашей кнопке:
            агент найдёт публикации, переведёт их на русский, подготовит краткие содержания и объединит в сюжеты.
          </NText>
        </NSpace>
      </NCard>

      <NAlert v-if="topics.fixedTopics.length && topics.subscribedTopics.length === 0" type="info" title="Первый шаг">
        Подпишитесь хотя бы на одну стартовую тему, затем откройте её и нажмите «Обновить новости».
      </NAlert>

      <NCard title="Создать свою тему">
        <NSpace>
          <NInput
            v-model:value="newTagName"
            placeholder="Название темы (2–40 символов)"
            style="max-width: 320px;"
            @keyup.enter="createTag"
          />
          <NButton type="primary" :loading="creating" @click="createTag">Добавить</NButton>
        </NSpace>
      </NCard>

      <div v-if="topics.status === 'loading'"><NSpin /></div>

      <NEmpty
        v-else-if="topics.allTopics.length === 0"
        description="Тем пока нет"
      />

      <NGrid v-else cols="1" responsive="screen" :x-gap="12" :y-gap="12">
        <NGridItem v-for="topic in topics.allTopics" :key="topic.id">
          <TopicCard
            :topic="topic"
            @toggle-subscribe="toggleSubscribe"
            @delete="confirmDelete"
          />
        </NGridItem>
      </NGrid>
    </NSpace>
  </AppLayout>
</template>
