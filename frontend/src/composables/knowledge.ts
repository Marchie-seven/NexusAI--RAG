import { ref } from 'vue'
import { api } from '../api'
import { messageOf } from '../api/client'
import type { KnowledgeBase } from '../types'

export function useKnowledgeOptions() {
  const bases = ref<KnowledgeBase[]>([])
  const loading = ref(false)
  const error = ref('')
  let request = 0

  async function load() {
    const id = ++request
    loading.value = true
    error.value = ''
    try {
      const first = await api.knowledge(1, 100)
      const items = [...first.items]
      for (let page = 2; items.length < first.total; page++) {
        const result = await api.knowledge(page, 100)
        if (id !== request || !result.items.length) break
        items.push(...result.items)
      }
      if (id === request) bases.value = items
    } catch (cause) {
      if (id === request) error.value = messageOf(cause)
    } finally {
      if (id === request) loading.value = false
    }
  }

  return { bases, loading, error, load }
}
