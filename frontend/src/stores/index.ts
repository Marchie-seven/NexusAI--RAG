import { computed, ref } from 'vue'
import { defineStore } from 'pinia'
import { api } from '../api'
import { messageOf, readToken, saveToken } from '../api/client'
import type { Conversation, LocalModelList, User } from '../types'

export const useAuth = defineStore('auth', () => {
  const user = ref<User | null>(null)
  const token = ref(readToken())
  const signedIn = computed(() => Boolean(token.value))

  async function signIn(email: string, password: string) {
    const result = await api.login({ email, password })
    saveToken(result.access_token)
    token.value = result.access_token
    user.value = result.user
  }

  function clear() {
    saveToken(null)
    token.value = null
    user.value = null
    useActivity().recent = []
    useActivity().activeKnowledge = ''
    useLocalModels().reset()
  }

  return { signedIn, user, signIn, clear }
})

export const useLocalModels = defineStore('local-models', () => {
  const catalog = ref<LocalModelList>()
  const loading = ref(false)
  const error = ref('')
  let fetchedAt = 0
  let request = 0

  async function load(refresh = false) {
    if (loading.value || !refresh && Date.now() - fetchedAt < 60000) return
    const id = ++request
    loading.value = true
    error.value = ''
    try {
      const value = await api.localModels(refresh)
      if (request === id) {
        catalog.value = value
        fetchedAt = Date.now()
      }
    } catch (cause) {
      if (request === id) error.value = messageOf(cause)
    } finally {
      if (request === id) loading.value = false
    }
  }

  function reset() {
    request++
    fetchedAt = 0
    catalog.value = undefined
    loading.value = false
    error.value = ''
  }

  return { catalog, loading, error, load, reset }
})

export const useTheme = defineStore('theme', () => {
  const theme = ref<'dark' | 'light'>(localStorage.getItem('nexusai.theme') === 'light' ? 'light' : 'dark')

  function apply(value: 'dark' | 'light') {
    theme.value = value
    localStorage.setItem('nexusai.theme', value)
    document.documentElement.dataset.theme = value
  }

  function toggle() {
    apply(theme.value === 'dark' ? 'light' : 'dark')
  }

  apply(theme.value)
  return { theme, apply, toggle }
})

export const useActivity = defineStore('activity', () => {
  const recent = ref<Conversation[]>([])
  const activeKnowledge = ref('')
  const chatReset = ref(0)
  let request = 0

  async function refresh() {
    const id = ++request
    if (!readToken()) return
    try {
      const result = await api.conversations(1, 4)
      if (id === request && readToken()) recent.value = result.items
    } catch {
      // The history screen offers a retry for the same data.
    }
  }

  return { recent, activeKnowledge, chatReset, refresh }
})

export const useAlerts = defineStore('alerts', () => {
  const notices = ref<{ id: number; text: string; error: boolean }[]>([])
  let nextId = 0

  function dismiss(id: number) {
    notices.value = notices.value.filter((notice) => notice.id !== id)
  }

  function show(text: string, error = false) {
    const id = ++nextId
    notices.value.push({ id, text, error })
    window.setTimeout(() => dismiss(id), error ? 8000 : 4300)
  }

  return { notices, show, dismiss }
})
