<script setup lang="ts">
import { computed, nextTick, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import {
  ArrowDown, ArrowRight, ArrowUp, BookOpen, Braces, Check, ChevronRight, Copy, FileText, GraduationCap,
  Brain, Layers3, LoaderCircle, RefreshCw, RotateCcw, Sparkles, Square,
} from '@lucide/vue'
import { api } from '../api'
import { messageOf } from '../api/client'
import BrandMark from '../components/BrandMark.vue'
import EmptyState from '../components/EmptyState.vue'
import KnowledgeSelect from '../components/KnowledgeSelect.vue'
import MarkdownText from '../components/MarkdownText.vue'
import Modal from '../components/Modal.vue'
import { useKnowledgeOptions } from '../composables/knowledge'
import { useActivity, useAlerts, useAuth, useLocalModels } from '../stores'
import type { ChatEvent, ChatMode, Citation, Conversation, Message } from '../types'

const route = useRoute()
const router = useRouter()
const activity = useActivity()
const alerts = useAlerts()
const auth = useAuth()
const models = useLocalModels()
const { bases, loading: basesLoading, error: basesError, load: loadBases } = useKnowledgeOptions()
const selected = ref('')
const mode = ref<ChatMode>('rag')
const thinking = ref(false)
const modelChoice = ref('')
const savingModel = ref(false)
const phase = ref('')
const conversation = ref<Conversation | null>(null)
const messages = ref<Message[]>([])
const total = ref(0)
const historyPage = ref(1)
const draft = ref('')
const loading = ref(false)
const loadingEarlier = ref(false)
const error = ref('')
const streamError = ref('')
const sending = ref(false)
const stopping = ref(false)
const scrollArea = ref<HTMLElement>()
const input = ref<HTMLTextAreaElement>()
const atBottom = ref(true)
const citation = ref<Citation>()
const copied = ref('')
const activeMessage = computed(() => messages.value.findLast((message) =>
  message.status === 'generating' || message.status === 'stopping'))
const latestAnswer = computed(() => messages.value.findLast((message) => message.role === 'assistant'))
const disabled = computed(() => loading.value || savingModel.value || !!error.value ||
  (mode.value === 'rag' && !selected.value) || sending.value || !!activeMessage.value)
const chatModels = computed(() => models.catalog?.models.filter(model => model.chat) || [])
const fallbackModel = computed(() => models.catalog?.default_model || '')
const modelName = computed(() => conversation.value
  ? conversation.value.model || fallbackModel.value
  : modelChoice.value || models.catalog?.preferred_model || fallbackModel.value)
const modelInfo = computed(() => chatModels.value.find(model => model.name === modelName.value))
const thinkHint = computed(() => {
  if (modelInfo.value?.thinking === 'required') return '此模型始终使用内部思考，Ollama 仅支持开启。'
  if (modelInfo.value?.thinking === 'unsupported') return '所选模型不支持思考模式'
  if (modelInfo.value?.thinking !== 'toggle') return '思考控制暂不可用'
  return ''
})
const suggestions = [
  { title: '梳理核心概念', text: '总结这份资料的三个核心概念，并解释它们之间的关系。', icon: Layers3 },
  { title: '用例子解释', text: '挑一个最重要的概念，用一个易懂的例子解释它。', icon: Braces },
  { title: '制定复习提纲', text: '根据资料整理一份复习提纲，按重要程度排列。', icon: GraduationCap },
]
const generalSuggestions = [
  { title: '解释一个概念', text: '用一个易懂的例子解释什么是机会成本。', icon: Braces },
  { title: '整理学习计划', text: '帮我设计一个七天的复习计划。', icon: GraduationCap },
]
const greeting = computed(() => auth.user?.display_name ? '你好，' + auth.user.display_name : '你好，今天想学什么？')
let controller: AbortController | null = null
let request = 0
let poll: number | undefined
let polling = false
let disposed = false
let scrollFrame = 0
let previousScrollTop = 0
let basesReady = false

function storeSelection() {
  if (selected.value) activity.activeKnowledge = selected.value
}

async function reloadBases() {
  await loadBases()
  basesReady = !basesError.value
  if (!conversation.value && !selected.value) {
    selected.value = bases.value.some((kb) => kb.id === activity.activeKnowledge)
      ? activity.activeKnowledge : bases.value[0]?.id || ''
  }
}

function switchMode(next: ChatMode) {
  if (next === mode.value) return
  mode.value = next
  thinking.value = false
  if (conversation.value) void router.push({ name: 'chat', params: { id: '' } })
  else void openChat('')
  if (next === 'rag' && !basesReady && !basesLoading.value) void reloadBases()
}

async function changeModel(event: Event) {
  const choice = (event.target as HTMLSelectElement).value
  if (!choice || savingModel.value || sending.value || activeMessage.value || choice === modelName.value) return
  const previous = modelChoice.value
  modelChoice.value = choice
  thinking.value = false
  savingModel.value = true
  try {
    await api.modelPreference(choice)
    if (models.catalog) models.catalog.preferred_model = choice
    if (conversation.value) await router.push({ name: 'chat', params: { id: '' } })
  } catch (cause) {
    modelChoice.value = previous
    alerts.show(messageOf(cause), true)
  } finally {
    savingModel.value = false
  }
}

function onScroll() {
  const area = scrollArea.value
  if (!area) return
  const top = area.scrollTop
  if (area.scrollHeight - top - area.clientHeight < 2) atBottom.value = true
  else if (top < previousScrollTop) atBottom.value = false
  previousScrollTop = top
}

async function scrollBottom(force = false) {
  await nextTick()
  const area = scrollArea.value
  if (!area) return
  if (!force) {
    onScroll()
    if (!atBottom.value) return
  }
  area.scrollTop = area.scrollHeight
  previousScrollTop = area.scrollTop
  atBottom.value = true
}

async function openChat(id: string) {
  if (id && conversation.value?.id === id) return
  const current = ++request
  controller?.abort()
  controller = null
  cancelAnimationFrame(scrollFrame)
  scrollFrame = 0
  previousScrollTop = 0
  atBottom.value = true
  sending.value = stopping.value = loadingEarlier.value = false
  conversation.value = null
  thinking.value = false
  phase.value = ''
  messages.value = []
  total.value = 0
  historyPage.value = 1
  draft.value = ''
  error.value = streamError.value = ''
  selected.value = bases.value.some((kb) => kb.id === activity.activeKnowledge) ? activity.activeKnowledge : bases.value[0]?.id || ''
  loading.value = Boolean(id)
  if (!id) return
  try {
    const [chat, page] = await Promise.all([api.conversation(id), api.messages(id)])
    if (current !== request) return
    conversation.value = chat
    mode.value = chat.mode
    if (chat.mode === 'rag' && !basesReady && !basesLoading.value) void reloadBases()
    selected.value = chat.knowledge_base_id || ''
    storeSelection()
    messages.value = page.items
    total.value = page.total
    loading.value = false
    await scrollBottom(true)
  } catch (cause) {
    if (current === request) error.value = messageOf(cause)
  } finally {
    if (current === request) loading.value = false
  }
}

watch(() => String(route.params.id || ''), openChat, { immediate: true })
watch(() => activity.chatReset, () => {
  if (!route.params.id) {
    void openChat('')
    input.value?.focus()
  }
})
watch(selected, storeSelection)

function merge(message: Message) {
  const index = messages.value.findIndex((item) => item.id === message.id)
  if (index < 0) {
    messages.value.push(message)
    messages.value.sort((a, b) => a.sequence - b.sequence)
  } else {
    messages.value[index] = message
  }
}

async function refreshActive(id: string, force = false) {
  if (polling || (!force && (!activeMessage.value || sending.value))) return
  polling = true
  try {
    const page = await api.messages(id)
    if (conversation.value?.id === id && !sending.value) {
      page.items.forEach(merge)
      total.value = page.total
      await scrollBottom()
    }
  } catch (cause) {
    if (force && conversation.value?.id === id) streamError.value ||= messageOf(cause)
  } finally {
    polling = false
  }
}

onMounted(() => {
  if (mode.value === 'rag') void reloadBases()
  void models.load()
  poll = window.setInterval(() => {
    if (conversation.value) void refreshActive(conversation.value.id)
  }, 4000)
})
onBeforeUnmount(() => {
  disposed = true
  request++
  controller?.abort()
  window.clearInterval(poll)
  cancelAnimationFrame(scrollFrame)
})

async function loadEarlier() {
  if (!conversation.value || loadingEarlier.value) return
  const id = conversation.value.id
  const area = scrollArea.value
  const previousHeight = area?.scrollHeight ?? 0
  loadingEarlier.value = true
  try {
    const result = await api.messages(id, historyPage.value + 1)
    if (conversation.value?.id !== id) return
    result.items.forEach((item) => {
      if (!messages.value.some((message) => message.id === item.id)) merge(item)
    })
    historyPage.value++
    total.value = result.total
    await nextTick()
    if (area) area.scrollTop += area.scrollHeight - previousHeight
  } catch (cause) {
    if (conversation.value?.id === id) alerts.show(messageOf(cause), true)
  } finally {
    if (conversation.value?.id === id) loadingEarlier.value = false
  }
}

async function submit(regenerate = false) {
  const content = regenerate ? undefined : draft.value.trim()
  if (disabled.value || content === '') return
  const generation = new AbortController()
  controller = generation
  sending.value = true
  stopping.value = false
  streamError.value = ''
  phase.value = mode.value === 'rag' ? '正在检索资料' : '正在等待模型'
  let id = conversation.value?.id
  try {
    if (!id) {
      const created = await api.createConversation({
        mode: mode.value, knowledge_base_id: mode.value === 'rag' ? selected.value : null,
        model: modelName.value || undefined,
      })
      if (disposed || controller !== generation) return
      conversation.value = created
      id = created.id
      await router.replace({ name: 'chat', params: { id } })
    }
    if (controller !== generation) return
    await scrollBottom(true)
    await api.send(id, content, thinking.value, generation.signal, (event: ChatEvent) => {
      if (controller !== generation) return
      if (event.name === 'start') {
        const isNew = !messages.value.some((item) => item.id === event.data.question.id)
        merge(event.data.question)
        merge(event.data.answer)
        if (isNew) total.value += 2
        if (!regenerate) draft.value = ''
      } else if (event.name === 'delta' && activeMessage.value) {
        phase.value = '生成中'
        activeMessage.value.content += event.data.text
      } else if (event.name === 'thinking' && activeMessage.value) {
        phase.value = '正在思考'
        activeMessage.value.thinking = (activeMessage.value.thinking || '') + event.data.text
      } else if (event.name === 'phase') {
        phase.value = event.data.stage === 'retrieving' ? '正在检索资料' : '正在等待模型'
      } else if (event.name === 'error') {
        streamError.value = event.data.message
      } else if (event.name === 'done') {
        if (event.data.message) merge(event.data.message)
        else streamError.value = '回答已停止，对话可能已被删除。'
      }
      if (!scrollFrame) scrollFrame = requestAnimationFrame(() => {
        scrollFrame = 0
        void scrollBottom()
      })
    })
  } catch (cause) {
    if (controller === generation && !generation.signal.aborted) streamError.value = messageOf(cause)
  } finally {
    if (controller === generation) {
      controller = null
      sending.value = stopping.value = false
      if (id) {
        void refreshActive(id, !!activeMessage.value || generation.signal.aborted)
        void activity.refresh()
      }
      await nextTick()
      input.value?.focus({ preventScroll: true })
    }
  }
}

async function stop() {
  if (stopping.value || !conversation.value) {
    controller?.abort()
    return
  }
  if (!activeMessage.value) {
    controller?.abort()
    return
  }
  const id = conversation.value.id
  stopping.value = true
  try {
    const message = await api.stop(id, activeMessage.value.id)
    if (conversation.value?.id === id) {
      if (!sending.value) merge(message)
      if (!sending.value) void refreshActive(id, true)
    }
  } catch (cause) {
    streamError.value = messageOf(cause)
    controller?.abort()
  } finally {
    stopping.value = false
  }
}

function onEnter(event: KeyboardEvent) {
  if (event.shiftKey || event.isComposing || event.keyCode === 229) return
  event.preventDefault()
  void submit()
}

function chooseSuggestion(text: string) {
  draft.value = text
  input.value?.focus()
}

async function copy(message: Message) {
  try {
    await navigator.clipboard.writeText(message.content)
    copied.value = message.id
    setTimeout(() => { if (copied.value === message.id) copied.value = '' }, 1800)
  } catch {
    alerts.show('无法访问剪贴板，请选中文字后复制。', true)
  }
}
</script>

<template>
  <Teleport to="#page-tools" defer>
    <KnowledgeSelect v-if="mode === 'rag'" v-model="selected" :bases="bases" :loading="basesLoading" :disabled="!!conversation || sending" />
  </Teleport>
  <section class="chat-view">
    <div ref="scrollArea" class="chat-scroll" role="region" aria-label="聊天消息" tabindex="0" @scroll.passive="onScroll">
      <EmptyState v-if="loading" loading />
      <EmptyState v-else-if="error" title="无法打开对话" :text="error" error>
        <button class="button secondary" @click="openChat(String(route.params.id || ''))">重试</button>
        <RouterLink class="text-link" :to="{ name: 'chat', params: { id: '' } }">新建对话</RouterLink>
      </EmptyState>
      <div v-else-if="!messages.length" class="chat-welcome">
        <div class="welcome-orbit" aria-hidden="true">
          <span></span><span></span><span></span>
          <i></i><i></i>
          <BrandMark :size="35" />
        </div>
        <h1>{{ greeting }}</h1>
        <p>{{ mode === 'rag' ? '在你的知识库里提问，查看参与回答的原文。' : '向本地模型提问，也可以接着上一轮继续讨论。' }}</p>
        <div class="prompt-cards">
          <button v-for="item in mode === 'rag' ? suggestions : generalSuggestions" :key="item.title" class="prompt-card" @click="chooseSuggestion(item.text)">
            <component :is="item.icon" :size="19" :stroke-width="1.8" />
            <span>{{ item.title }}</span><ArrowRight :size="15" class="prompt-arrow" />
          </button>
        </div>
      </div>
      <div v-else class="message-list">
        <div v-if="total > messages.length" class="load-earlier">
          <button class="button secondary" :disabled="loadingEarlier" @click="loadEarlier">
            <LoaderCircle v-if="loadingEarlier" :size="15" class="spin" /> 加载更早消息
          </button>
        </div>
        <article v-for="message in messages" :key="message.id" class="message" :class="'message-' + message.role">
          <BrandMark v-if="message.role === 'assistant'" :size="18" />
          <div class="message-inner">
            <template v-if="message.role === 'user'"><p class="user-bubble">{{ message.content }}</p></template>
            <template v-else>
              <div class="message-label">NexusAI <span v-if="message.model" class="muted compact">{{ message.model }}</span></div>
              <details v-if="message.thinking" class="thought-panel">
                <summary><Brain :size="15" /> 模型思考</summary>
                <pre>{{ message.thinking }}</pre>
              </details>
              <MarkdownText v-if="message.content" :content="message.content" />
              <div v-if="message.status === 'generating' || message.status === 'stopping'" class="thinking" role="status">
                <span class="thinking-dots"><i></i><i></i><i></i></span>
                {{ message.status === 'stopping' || stopping ? '正在停止' : message.content ? '生成中' : phase || '正在等待模型' }}
              </div>
              <p v-if="message.error_message" class="inline-error">{{ message.error_message }}</p>
              <p v-else-if="message.status === 'cancelled'" class="muted compact">已停止生成</p>
              <div v-if="message.citations.length" class="sources">
                <div class="sources-label"><BookOpen :size="15" /> 原文来源 · {{ message.citations.length }}</div>
                <div class="source-list">
                  <button v-for="source in message.citations" :key="source.chunk_id" class="source-card" @click="citation = source">
                    <span class="source-number">{{ source.number }}</span>
                    <span><strong>{{ source.filename }}</strong><small>{{ source.page_number ? '第 ' + source.page_number + ' 页' : '片段 ' + (source.chunk_index + 1) }}</small></span>
                    <ChevronRight :size="15" />
                  </button>
                </div>
              </div>
              <div v-if="!['generating', 'stopping'].includes(message.status)" class="message-actions">
                <button v-if="message.content" class="icon-button small" :aria-label="copied === message.id ? '已复制' : '复制回答'" title="复制回答" @click="copy(message)">
                  <Check v-if="copied === message.id" :size="16" /><Copy v-else :size="16" />
                </button>
                <button v-if="message.id === latestAnswer?.id && (mode === 'general' || selected)" class="icon-button small" aria-label="重新生成" title="重新生成"
                  :disabled="disabled" @click="submit(true)"><RotateCcw :size="16" /></button>
              </div>
            </template>
          </div>
        </article>
      </div>
    </div>
    <div class="composer-area">
      <div v-if="!atBottom && messages.length" class="jump-wrap">
        <button class="icon-button jump-button" aria-label="跳到最新消息" @click="scrollBottom(true)"><ArrowDown :size="18" /></button>
      </div>
      <div v-if="streamError" class="inline-error composer-notice" role="alert">{{ streamError }}</div>
      <div v-if="mode === 'rag' && basesError" class="inline-error composer-notice" role="alert">{{ basesError }} <button class="text-link" @click="reloadBases">重新加载</button></div>
      <div v-else-if="mode === 'rag' && conversation && !conversation.knowledge_base_id" class="composer-notice muted">
        关联的知识库已删除。<RouterLink class="text-link" :to="{ name: 'chat', params: { id: '' } }">开始新对话</RouterLink>
      </div>
      <div v-else-if="mode === 'rag' && !basesLoading && !bases.length" class="composer-notice muted">
        <BookOpen :size="16" /> 要开始提问，请先<RouterLink class="text-link" :to="{ name: 'knowledge', query: { create: '1' } }">创建知识库</RouterLink>并上传资料。
      </div>
      <form class="composer" @submit.prevent="submit()">
        <textarea ref="input" v-model="draft" maxlength="2000" rows="2" aria-label="输入学习问题" placeholder="输入你想了解的问题…"
          :disabled="loading || !!error || mode === 'rag' && !!conversation && !conversation.knowledge_base_id" @keydown.enter="onEnter" />
        <div class="composer-controls">
          <div class="composer-tools">
            <div class="mode-tabs" aria-label="对话模式">
              <button type="button" :aria-pressed="mode === 'general'" :disabled="sending || !!activeMessage" @click="switchMode('general')"><Sparkles :size="14" />普通对话</button>
              <button type="button" :aria-pressed="mode === 'rag'" :disabled="sending || !!activeMessage" @click="switchMode('rag')"><BookOpen :size="14" />知识库问答</button>
            </div>
            <label class="model-picker">
              <span class="sr-only">对话模型</span>
              <select :value="modelName" :disabled="sending || !!activeMessage || savingModel || models.loading"
                :title="conversation ? '切换模型将开启新对话' : ''" @change="changeModel">
                <option v-if="!modelInfo" :value="modelName">{{ modelName || '默认模型' }}</option>
                <option v-for="model in chatModels" :key="model.name" :value="model.name">{{ model.name }}</option>
              </select>
            </label>
            <button type="button" class="icon-button small" aria-label="刷新本地模型" title="刷新本地模型" :disabled="models.loading || sending" @click="models.load(true)"><RefreshCw :size="15" /></button>
            <label class="thinking-toggle" :title="thinkHint">
              <input v-model="thinking" type="checkbox" :disabled="!!thinkHint || sending || !!activeMessage">
              <Brain :size="15" /> 深度思考
            </label>
          </div>
          <div class="compose-actions">
            <span v-if="draft.length > 1800" class="muted compact">{{ draft.length }}/2000</span>
            <button v-if="sending || activeMessage" type="button" class="button stop-button" aria-label="停止生成"
              :disabled="stopping || activeMessage?.status === 'stopping'" @click="stop">
              <LoaderCircle v-if="stopping" :size="16" class="spin" /><Square v-else :size="15" />
            </button>
            <button v-else type="submit" class="button send-button" :disabled="disabled || !draft.trim()" aria-label="发送问题"><ArrowUp :size="22" /></button>
          </div>
        </div>
      </form>
      <p v-if="thinkHint || models.error || models.catalog?.error" class="composer-foot">
        {{ models.error || models.catalog?.error || thinkHint }}
      </p>
      <p class="composer-foot">AI 回答可能有误，请核对原文。<span> · </span><RouterLink :to="{ name: 'settings', hash: '#privacy' }">资料如何使用</RouterLink></p>
    </div>
    <Modal v-if="citation" :title="'原文片段 · ' + citation.number" wide @close="citation = undefined">
      <div class="source-modal-meta"><FileText :size="18" /><strong>{{ citation.filename }}</strong><span>{{ citation.page_number ? '第 ' + citation.page_number + ' 页' : '片段 ' + (citation.chunk_index + 1) }}</span></div>
      <blockquote class="plain-preview">{{ citation.excerpt }}</blockquote>
    </Modal>
  </section>
</template>
