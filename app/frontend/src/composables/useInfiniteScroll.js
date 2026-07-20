import { onBeforeUnmount, onMounted, ref } from 'vue'

export function useInfiniteScroll(onReach, options = {}) {
  const sentinel = ref(null)
  let observer = null

  const { rootMargin = '200px' } = options

  onMounted(() => {
    if (!sentinel.value) return
    observer = new IntersectionObserver(
      (entries) => {
        if (entries[0].isIntersecting) onReach()
      },
      { rootMargin }
    )
    observer.observe(sentinel.value)
  })

  onBeforeUnmount(() => {
    if (observer) observer.disconnect()
  })

  return { sentinel }
}