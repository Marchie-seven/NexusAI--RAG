<script setup lang="ts">
import { computed, nextTick, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import {
  ArrowDown, ArrowRight, ArrowUp, BookOpen, Braces, Check, ChevronRight, Copy, FileText, GraduationCap,
  Layers3, LoaderCircle, RotateCcw, Sparkles, Square,
} from '@lucide/vue'
import { api } from '../api'
import { messageOf } from '../api/client'
import BrandMark from '../components/BrandMark.vue'
import EmptyState from '../components/EmptyState.vue'
import KnowledgeSelect from '../components/KnowledgeSelect.vue'
import MarkdownText from '../components/MarkdownText.vue'
import Modal from '../components/Modal.vue'
import { useKnowledgeOptions } from '../composables/knowledge'
import { useActivity, useAlerts, useAuth } from '../stores'
import type { ChatEvent, Citation, Conversation, Message } from '../types'

const route = useRoute()
const router = useRouter()
const activity = useActivity()
const alerts = useAlerts()
const auth = useAuth()
const { bases, loading: basesLoading, error: basesError, load: loadBases } = useKnowledgeOptions()
const selected = ref('')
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
const disabled = computed(() => loading.value || !!error.value || !selected.value || sending.value || !!activeMessage.value)
const suggestions = [
  { title: '梳理核心概念', text: '总结这份资料的三个核心概念，并解释它们之间的关系。', icon: Layers3 },
  { title: '用例子解释', text: '挑一个最重要的概念，用一个易懂的例子解释它。', icon: Braces },
  { title: '制定复习提纲', text: '根据资料整理一份复习提纲，按重要程度排列。', icon: GraduationCap },
]
const greeting = computed(() => auth.user?.display_name ? '你好，' + auth.user.display_name : '你好，今天想学什么？')
let controller: AbortController | null = null
let request = 0
let poll: number | undefined
let polling = false
let disposed = false

function storeSelection() {
  if (selected.value) activity.activeKnowledge = selected.value
}

async function reloadBases() {
  await loadBases()
  if (!conversation.value && !selected.value) {
    selected.value = bases.value.some((kb) => kb.id === activity.activeKnowledge)
      ? activity.activeKnowledge : bases.value[0]?.id || ''
  }
}

function onScroll() {
  const area = scrollArea.value
  if (area) atBottom.value = area.scrollHeight - area.scrollTop - area.clientHeight < 105
}

async function scrollBottom(force = false) {
  if (!atBottom.value && !force) return
  await nextTick()
  const area = scrollArea.value
  if (area) area.scrollTop = area.scrollHeight
  atBottom.value = true
}

async function openChat(id: string) {
  if (id && conversation.value?.id === id) return
  const current = ++request
  controller?.abort()
  controller = null
  sending.value = stopping.value = loadingEarlier.value = false
  conversation.value = null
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
    selected.value = chat.knowledge_base_id || ''
    storeSelection()
    messages.value = page.items
    total.value = page.total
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
  void reloadBases()
  poll = window.setInterval(() => {
    if (conversation.value) void refreshActive(conversation.value.id)
  }, 2300)
})
onBeforeUnmount(() => {
  disposed = true
  request++
  controller?.abort()
  window.clearInterval(poll)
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
  let id = conversation.value?.id
  try {
    if (!id) {
      const created = await api.createConversation(selected.value)
      if (disposed || controller !== generation) return
      conversation.value = created
      id = created.id
      await router.replace({ name: 'chat', params: { id } })
    }
    if (controller !== generation) return
    await scrollBottom(true)
    await api.send(id, content, generation.signal, (event: ChatEvent) => {
      if (controller !== generation) return
      if (event.name === 'start') {
        const isNew = !messages.value.some((item) => item.id === event.data.question.id)
        merge(event.data.question)
        merge(event.data.answer)
        if (isNew) total.value += 2
        if (!regenerate) draft.value = ''
      } else if (event.name === 'delta' && activeMessage.value) {
        activeMessage.value.content += event.data.text
      } else if (event.name === 'error') {
        streamError.value = event.data.message
      } else if (event.name === 'done') {
        if (event.data.message) merge(event.data.message)
        else streamError.value = '回答已停止，对话可能已被删除。'
      }
      void scrollBottom()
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
      void reloadBases()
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
    <KnowledgeSelect v-model="selected" :bases="bases" :loading="basesLoading" :disabled="!!conversation || sending" />
  </Teleport>
  <section class="chat-view">
    <div ref="scrollArea" class="chat-scroll" @scroll.passive="onScroll">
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
        <p>在你的知识库里提问，每个有依据的回答都能追溯到原文。</p>
        <div class="prompt-cards">
          <button v-for="item in suggestions" :key="item.title" class="prompt-card" @click="chooseSuggestion(item.text)">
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
              <div class="message-label">NexusAI</div>
              <MarkdownText v-if="message.content" :content="message.content" />
              <div v-if="message.status === 'generating' || message.status === 'stopping'" class="thinking" role="status">
                <span class="thinking-dots"><i></i><i></i><i></i></span>
                {{ message.status === 'stopping' || stopping ? '正在停止' : message.content ? '生成中' : '正在检索资料' }}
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
                <button v-if="message.id === latestAnswer?.id && selected" class="icon-button small" aria-label="重新生成" title="重新生成"
                  :disabled="disabled" @click="submit(true)"><RotateCcw :size="16" /></button>
              </div>
            </template>
          </div>
        </article>
      </div>
    </div>
    <div v-if="!atBottom && messages.length" class="jump-wrap">
      <button class="icon-button jump-button" aria-label="跳到最新消息" @click="scrollBottom(true)"><ArrowDown :size="18" /></button>
    </div>
    <div class="composer-area">
      <div v-if="streamError" class="inline-error composer-notice" role="alert">{{ streamError }}</div>
      <div v-if="basesError" class="inline-error composer-notice" role="alert">{{ basesError }} <button class="text-link" @click="reloadBases">重新加载</button></div>
      <div v-else-if="conversation && !conversation.knowledge_base_id" class="composer-notice muted">
        关联的知识库已删除。<RouterLink class="text-link" :to="{ name: 'chat', params: { id: '' } }">开始新对话</RouterLink>
      </div>
      <div v-else-if="!basesLoading && !bases.length" class="composer-notice muted">
        <BookOpen :size="16" /> 要开始提问，请先<RouterLink class="text-link" :to="{ name: 'knowledge', query: { create: '1' } }">创建知识库</RouterLink>并上传资料。
      </div>
      <form class="composer" @submit.prevent="submit()">
        <textarea ref="input" v-model="draft" maxlength="2000" rows="2" aria-label="输入学习问题" placeholder="输入你想了解的问题…"
          :disabled="loading || !!error || !!conversation && !conversation.knowledge_base_id" @keydown.enter="onEnter" />
        <div class="composer-controls">
          <span class="composer-mode"><Sparkles :size="15" /> 基于知识库回答</span>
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
      <p class="composer-foot">AI 回答可能有误，请核对原文。<span> · </span><RouterLink :to="{ name: 'settings', hash: '#privacy' }">资料如何使用</RouterLink></p>
    </div>
    <Modal v-if="citation" :title="'原文片段 · ' + citation.number" wide @close="citation = undefined">
      <div class="source-modal-meta"><FileText :size="18" /><strong>{{ citation.filename }}</strong><span>{{ citation.page_number ? '第 ' + citation.page_number + ' 页' : '片段 ' + (citation.chunk_index + 1) }}</span></div>
      <blockquote class="plain-preview">{{ citation.excerpt }}</blockquote>
    </Modal>
  </section>
</template>
