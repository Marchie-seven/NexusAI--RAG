<script setup lang="ts">
import { onMounted, ref } from 'vue'
import { ArrowRight, History, LoaderCircle, MessageSquare, Pencil, Plus, Trash2 } from '@lucide/vue'
import { api } from '../api'
import { messageOf } from '../api/client'
import ConfirmDialog from '../components/ConfirmDialog.vue'
import EmptyState from '../components/EmptyState.vue'
import Modal from '../components/Modal.vue'
import Pagination from '../components/Pagination.vue'
import { timeText } from '../composables/format'
import { useKnowledgeOptions } from '../composables/knowledge'
import { useActivity, useAlerts } from '../stores'
import type { Conversation } from '../types'

const activity = useActivity()
const alerts = useAlerts()
const { bases, load: loadBases } = useKnowledgeOptions()
const items = ref<Conversation[]>([])
const loading = ref(false)
const busy = ref(false)
const error = ref('')
const formError = ref('')
const total = ref(0)
const page = ref(1)
const editing = ref<Conversation>()
const removing = ref<Conversation>()
const title = ref('')
let request = 0

async function load(target = page.value) {
  const id = ++request
  loading.value = true
  error.value = ''
  try {
    const result = await api.conversations(target)
    if (id !== request) return
    if (!result.items.length && target > 1) {
      await load(target - 1)
      return
    }
    items.value = result.items
    total.value = result.total
    page.value = result.page
  } catch (cause) {
    if (id === request) error.value = messageOf(cause)
  } finally {
    if (id === request) loading.value = false
  }
}

onMounted(() => {
  void load()
  void loadBases()
})

function baseName(id: string | null) {
  return id ? bases.value.find((kb) => kb.id === id)?.name || '知识库' : '知识库已删除'
}

function edit(item: Conversation) {
  title.value = item.title
  editing.value = item
  formError.value = ''
}

async function rename() {
  if (!editing.value || !title.value.trim() || busy.value) return
  busy.value = true
  formError.value = ''
  try {
    await api.renameConversation(editing.value.id, title.value.trim())
    editing.value = undefined
    alerts.show('对话标题已保存。')
    await Promise.all([load(), activity.refresh()])
  } catch (cause) {
    formError.value = messageOf(cause)
  } finally {
    busy.value = false
  }
}

async function remove() {
  if (!removing.value || busy.value) return
  busy.value = true
  try {
    await api.deleteConversation(removing.value.id)
    removing.value = undefined
    alerts.show('对话已删除。')
    await Promise.all([load(), activity.refresh()])
  } catch (cause) {
    alerts.show(messageOf(cause), true)
  } finally {
    busy.value = false
  }
}
</script>

<template>
  <section class="page-view">
    <div class="page-heading">
      <div><h1>历史对话</h1><p>回顾你的问题、回答和对应的原文片段。</p></div>
      <RouterLink class="button primary" :to="{ name: 'chat', params: { id: '' } }"><Plus :size="17" />新建对话</RouterLink>
    </div>
    <EmptyState v-if="error" title="历史记录加载失败" :text="error" error><button class="button secondary" @click="load()">重试</button></EmptyState>
    <EmptyState v-else-if="loading && !items.length" loading />
    <EmptyState v-else-if="!items.length" title="还没有历史对话" text="开始一次提问后，可以在这里继续学习。">
      <template #icon><History :size="26" /></template>
      <RouterLink class="button primary" :to="{ name: 'chat', params: { id: '' } }">开始对话</RouterLink>
    </EmptyState>
    <div v-else class="history-list" :aria-busy="loading">
      <article v-for="item in items" :key="item.id" class="history-row">
        <RouterLink class="history-link" :to="{ name: 'chat', params: { id: item.id } }">
          <span class="tile-icon"><MessageSquare :size="20" /></span>
          <span><strong>{{ item.title }}</strong><small>{{ item.mode === 'general' ? '普通对话' : baseName(item.knowledge_base_id) }} · {{ item.model || '模型未记录' }} · {{ timeText(item.updated_at) }}</small></span>
          <ArrowRight :size="17" class="history-arrow" />
        </RouterLink>
        <div class="row-actions">
          <button class="icon-button small" :aria-label="'重命名 ' + item.title" title="重命名" @click="edit(item)"><Pencil :size="16" /></button>
          <button class="icon-button small danger-hover" :aria-label="'删除 ' + item.title" title="删除对话" @click="removing = item"><Trash2 :size="16" /></button>
        </div>
      </article>
    </div>
    <Pagination :page="page" :total="total" :disabled="loading" @change="load" />
    <Modal v-if="editing" title="修改对话标题" :locked="busy" @close="editing = undefined">
      <form id="rename-form" class="form-stack" @submit.prevent="rename">
        <label class="field">标题<input v-model.trim="title" required maxlength="120" autofocus></label>
        <p v-if="formError" class="inline-error" role="alert">{{ formError }}</p>
      </form>
      <template #footer>
        <button class="button secondary" :disabled="busy" @click="editing = undefined">取消</button>
        <button class="button primary" type="submit" form="rename-form" :disabled="busy || !title"><LoaderCircle v-if="busy" class="spin" :size="16" />保存</button>
      </template>
    </Modal>
    <ConfirmDialog v-if="removing" title="删除对话" :description="'确定删除「' + removing.title + '」及其全部消息？'" :busy="busy" @close="removing = undefined" @confirm="remove" />
  </section>
</template>
