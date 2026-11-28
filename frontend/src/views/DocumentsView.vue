<script setup lang="ts">
import { computed, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { BookOpen, Eye, FileText, LoaderCircle, RefreshCw, Sparkles, Trash2, UploadCloud } from '@lucide/vue'
import { api } from '../api'
import { messageOf } from '../api/client'
import ConfirmDialog from '../components/ConfirmDialog.vue'
import EmptyState from '../components/EmptyState.vue'
import KnowledgeSelect from '../components/KnowledgeSelect.vue'
import MarkdownText from '../components/MarkdownText.vue'
import Modal from '../components/Modal.vue'
import Pagination from '../components/Pagination.vue'
import { fileSize, timeText } from '../composables/format'
import { useKnowledgeOptions } from '../composables/knowledge'
import { useActivity, useAlerts } from '../stores'
import type { Preview, StudyDocument, Summary } from '../types'

const route = useRoute()
const router = useRouter()
const activity = useActivity()
const alerts = useAlerts()
const { bases, loading: basesLoading, error: basesError, load: loadBases } = useKnowledgeOptions()
const selected = ref('')
const items = ref<StudyDocument[]>([])
const loading = ref(false)
const error = ref('')
const total = ref(0)
const page = ref(1)
const maxMb = ref<number>()
const dragOver = ref(false)
const uploader = ref<HTMLInputElement>()
const uploadMessage = ref('')
const progress = ref<number>()
const uploadErrors = ref<string[]>([])
const busyRow = ref('')
const removeTarget = ref<StudyDocument>()
const previewTarget = ref<StudyDocument>()
const preview = ref<Preview>()
const previewPage = ref(1)
const previewLoading = ref(false)
const previewError = ref('')
const summaryTarget = ref<StudyDocument>()
const summary = ref<Summary>()
const summaryError = ref('')
const summaryLoading = ref(false)
const summaryStep = ref('')
const labelStatus = { pending: '等待处理', processing: '正在处理', completed: '已完成', failed: '处理失败' }
const activeBase = computed(() => bases.value.find((item) => item.id === selected.value))
let summaryAbort: AbortController | null = null
let request = 0
let timer: number | undefined
let mounted = true

function selectBase() {
  const candidate = String(route.query.kb || activity.activeKnowledge)
  selected.value = bases.value.some((kb) => kb.id === candidate) ? candidate : bases.value[0]?.id || ''
}

async function reloadBases() {
  await loadBases()
  selectBase()
}

onMounted(async () => {
  await reloadBases()
  try {
    maxMb.value = (await api.settings()).max_upload_size_mb
  } catch (cause) {
    alerts.show(messageOf(cause), true)
  }
  if (mounted) {
    timer = window.setInterval(() => {
      if (items.value.some((item) => ['processing', 'pending'].includes(item.status)) && !loading.value && !uploadMessage.value) {
        void load(page.value, true)
      }
    }, 2400)
  }
})
onBeforeUnmount(() => {
  mounted = false
  request++
  window.clearInterval(timer)
  closeSummary()
})

watch(() => route.query.kb, selectBase)
watch(selected, (value) => {
  ++request
  items.value = []
  page.value = 1
  total.value = 0
  error.value = ''
  uploadErrors.value = []
  if (value) {
    activity.activeKnowledge = value
    if (route.query.kb !== value) void router.replace({ name: 'documents', query: { kb: value } })
    void load()
  }
})

async function load(target = page.value, quiet = false) {
  const id = ++request
  const kb = selected.value
  if (!kb) return
  if (!quiet) loading.value = true
  error.value = ''
  try {
    const result = await api.documents(kb, target)
    if (id !== request) return
    if (!result.items.length && target > 1) {
      await load(target - 1, quiet)
      return
    }
    items.value = result.items
    page.value = result.page
    total.value = result.total
  } catch (cause) {
    if (id === request) error.value = messageOf(cause)
  } finally {
    if (id === request) loading.value = false
  }
}

function inputFiles(event: Event) {
  const input = event.target as HTMLInputElement
  const selectedFiles = Array.from(input.files || [])
  input.value = ''
  void upload(selectedFiles)
}

function dropped(event: DragEvent) {
  dragOver.value = false
  void upload(Array.from(event.dataTransfer?.files || []))
}

async function upload(files: File[]) {
  if (!selected.value || uploadMessage.value || !files.length) return
  const id = selected.value
  uploadErrors.value = []
  let added = 0
  for (const [index, file] of files.entries()) {
    if (!mounted) return
    const type = file.name.split('.').pop()?.toLowerCase() || ''
    if (!['pdf', 'docx', 'txt', 'md', 'markdown'].includes(type)) {
      uploadErrors.value.push(file.name + '：不支持的文件类型')
      continue
    }
    if (file.size === 0 || (maxMb.value && file.size > maxMb.value * 1024 ** 2)) {
      uploadErrors.value.push(file.name + '：文件为空或超过大小限制')
      continue
    }
    uploadMessage.value = '正在上传 ' + (index + 1) + ' / ' + files.length + ' · ' + file.name
    progress.value = 0
    try {
      await api.upload(id, file, (value) => { progress.value = value })
      added++
    } catch (cause) {
      uploadErrors.value.push(file.name + '：' + messageOf(cause))
    }
  }
  uploadMessage.value = ''
  progress.value = undefined
  if (added && mounted) {
    alerts.show(added + ' 个文件已加入处理队列。')
    if (selected.value === id) await load(1)
  }
}

async function retry(item: StudyDocument) {
  if (busyRow.value) return
  busyRow.value = item.id
  try {
    await api.retry(item.id)
    alerts.show('文件已重新加入处理队列。')
    await load()
  } catch (cause) {
    alerts.show(messageOf(cause), true)
  } finally {
    busyRow.value = ''
  }
}

async function remove() {
  const item = removeTarget.value
  if (!item || busyRow.value) return
  busyRow.value = item.id
  try {
    const result = await api.deleteDocument(item.id)
    removeTarget.value = undefined
    alerts.show(result.cleanup_pending ? '文件已移除，后台正在清理向量。' : '文件及向量已删除。')
    await load()
  } catch (cause) {
    alerts.show(messageOf(cause), true)
  } finally {
    busyRow.value = ''
  }
}

async function openPreview(item: StudyDocument, nextPage = 1) {
  previewTarget.value = item
  preview.value = undefined
  previewPage.value = nextPage
  previewError.value = ''
  previewLoading.value = true
  try {
    const result = await api.preview(item.id, nextPage)
    if (previewTarget.value?.id === item.id) preview.value = result
  } catch (cause) {
    if (previewTarget.value?.id === item.id) previewError.value = messageOf(cause)
  } finally {
    if (previewTarget.value?.id === item.id) previewLoading.value = false
  }
}

async function openSummary(item: StudyDocument) {
  summaryTarget.value = item
  summary.value = undefined
  summaryError.value = ''
  summaryStep.value = ''
  summaryLoading.value = true
  try {
    const result = await api.summary(item.id)
    if (summaryTarget.value?.id === item.id) summary.value = result
  } catch (cause) {
    if (summaryTarget.value?.id === item.id) summaryError.value = messageOf(cause)
  } finally {
    if (summaryTarget.value?.id === item.id) summaryLoading.value = false
  }
}

function closeSummary() {
  summaryAbort?.abort()
  summaryAbort = null
  summaryTarget.value = undefined
}

async function generateSummary(item: StudyDocument) {
  if (summaryLoading.value) return
  const abort = new AbortController()
  summaryAbort = abort
  summaryLoading.value = true
  summaryStep.value = '正在生成总结…'
  summaryError.value = ''
  try {
    await api.generateSummary(item.id, abort.signal, (event) => {
      if (summaryAbort !== abort) return
      if (event.name === 'progress') {
        summaryStep.value = event.data.completed === event.data.total
          ? '正在汇总各段要点…' : '已总结 ' + event.data.completed + ' / ' + event.data.total + ' 段'
      } else if (event.name === 'error') summaryError.value = event.data.message
      else if (event.name === 'done' && event.data.summary) {
        summary.value = event.data.summary
        alerts.show('文档总结已保存。')
      }
    })
  } catch (cause) {
    if (summaryAbort === abort && !abort.signal.aborted) summaryError.value = messageOf(cause)
  } finally {
    if (summaryAbort === abort) {
      summaryAbort = null
      summaryLoading.value = false
      summaryStep.value = ''
    }
  }
}
</script>

<template>
  <Teleport to="#page-tools" defer>
    <KnowledgeSelect v-model="selected" :bases="bases" :loading="basesLoading" :disabled="!!uploadMessage" />
  </Teleport>
  <section class="page-view">
    <div class="page-heading"><div><h1>文件管理</h1><p>上传资料，查看解析进度、原文和 AI 总结。</p></div></div>
    <EmptyState v-if="basesLoading && !bases.length" loading />
    <EmptyState v-else-if="basesError" title="知识库加载失败" :text="basesError" error><button class="button secondary" @click="reloadBases">重试</button></EmptyState>
    <EmptyState v-else-if="!activeBase" title="请先创建知识库" text="每个文件都归属一个知识库。">
      <template #icon><BookOpen :size="26" /></template>
      <RouterLink class="button primary" :to="{ name: 'knowledge', query: { create: '1' } }">创建知识库</RouterLink>
    </EmptyState>
    <template v-else>
      <div class="upload-zone" :class="{ 'drag-over': dragOver }" @dragover.prevent="dragOver = !uploadMessage" @dragleave="dragOver = false" @drop.prevent="dropped">
        <input ref="uploader" class="sr-only" type="file" accept=".pdf,.docx,.txt,.md,.markdown" multiple tabindex="-1" @change="inputFiles">
        <span class="tile-icon"><UploadCloud :size="25" /></span>
        <h2>{{ uploadMessage || '拖拽学习资料到这里' }}</h2>
        <p>PDF、DOCX、TXT、Markdown<span v-if="maxMb"> · 每个文件最多 {{ maxMb }} MB</span></p>
        <progress v-if="progress !== undefined" class="upload-progress" :value="progress" max="100">{{ progress }}%</progress>
        <button v-else class="button secondary" @click="uploader?.click()">选择文件</button>
      </div>
      <ul v-if="uploadErrors.length" class="inline-error upload-errors" role="alert"><li v-for="(text, index) in uploadErrors" :key="index">{{ text }}</li></ul>
      <div class="section-heading">
        <div><h2>{{ activeBase.name }}</h2><p class="muted">{{ total }} 个文件</p></div>
        <button class="icon-button" aria-label="刷新文件列表" title="刷新文件列表" :disabled="loading" @click="load()"><RefreshCw :size="17" :class="{ spin: loading }" /></button>
      </div>
      <EmptyState v-if="error" title="文件列表加载失败" :text="error" error><button class="button secondary" @click="load()">重试</button></EmptyState>
      <EmptyState v-else-if="loading && !items.length" loading />
      <EmptyState v-else-if="!items.length" title="暂无文件" text="上传第一份资料，开始建立可提问的知识库。"><template #icon><FileText :size="25" /></template></EmptyState>
      <div v-else class="table-wrap" :aria-busy="loading">
        <table class="data-table files-table">
          <thead><tr><th scope="col">文件名称</th><th scope="col">类型</th><th scope="col">大小</th><th scope="col">状态</th><th scope="col">上传时间</th><th scope="col">操作</th></tr></thead>
          <tbody>
            <tr v-for="item in items" :key="item.id">
              <td><div class="file-cell"><span class="file-icon"><FileText :size="19" /></span><strong :title="item.filename">{{ item.filename }}</strong></div></td>
              <td>{{ item.extension.toUpperCase() }}</td>
              <td>{{ fileSize(item.size_bytes) }}</td>
              <td>
                <span class="status-pill" :class="'status-' + item.status"><i></i>{{ labelStatus[item.status] }}</span>
                <small v-if="item.status === 'failed' && item.error_message" class="file-error">{{ item.error_message }}</small>
              </td>
              <td>{{ timeText(item.created_at) }}</td>
              <td><div class="row-actions">
                <template v-if="item.status === 'completed'">
                  <button class="icon-button small" title="预览原文" :aria-label="'预览 ' + item.filename" @click="openPreview(item)"><Eye :size="17" /></button>
                  <button class="icon-button small" title="AI 总结" :aria-label="'总结 ' + item.filename" @click="openSummary(item)"><Sparkles :size="17" /></button>
                </template>
                <button v-if="item.status === 'failed'" class="icon-button small" title="重新解析" :aria-label="'重新解析 ' + item.filename" :disabled="!!busyRow" @click="retry(item)"><RefreshCw :size="17" :class="{ spin: busyRow === item.id }" /></button>
                <button class="icon-button small danger-hover" title="删除文件" :aria-label="'删除 ' + item.filename" :disabled="!!busyRow" @click="removeTarget = item"><Trash2 :size="16" /></button>
              </div></td>
            </tr>
          </tbody>
        </table>
      </div>
      <Pagination :page="page" :total="total" :disabled="loading" @change="load" />
    </template>
    <ConfirmDialog v-if="removeTarget" title="删除文件" :description="'确定删除「' + removeTarget.filename + '」？原始文件、文本切片和向量将一并清理。'" :busy="!!busyRow" @close="removeTarget = undefined" @confirm="remove" />
    <Modal v-if="previewTarget" :title="previewTarget.filename" wide @close="previewTarget = undefined">
      <EmptyState v-if="previewLoading" loading />
      <EmptyState v-else-if="previewError" title="无法预览" :text="previewError" error><button class="button secondary" @click="openPreview(previewTarget, previewPage)">重试</button></EmptyState>
      <template v-else-if="preview">
        <pre class="plain-preview">{{ preview.text }}</pre>
        <Pagination :page="previewPage" :total="preview.total_characters" :size="5000" @change="openPreview(previewTarget, $event)" />
      </template>
    </Modal>
    <Modal v-if="summaryTarget" :title="'AI 总结 · ' + summaryTarget.filename" wide @close="closeSummary">
      <p v-if="summaryLoading" class="loading-inline"><LoaderCircle class="spin" :size="19" />{{ summaryStep || '读取已保存的总结…' }}</p>
      <p v-if="summaryError" class="inline-error" role="alert">{{ summaryError }}</p>
      <MarkdownText v-if="summary?.content" :content="summary.content" />
      <p v-else-if="!summaryLoading" class="muted">生成概述、核心知识点、重点内容和学习建议。使用第三方模型时，文档内容将分段发送给模型服务商。</p>
      <template #footer>
        <button v-if="summaryLoading && summaryStep" class="button secondary" @click="summaryAbort?.abort()">取消生成</button>
        <button v-else class="button primary" :disabled="summaryLoading" @click="generateSummary(summaryTarget)"><Sparkles :size="16" />{{ summary?.content ? '重新总结' : '生成总结' }}</button>
      </template>
    </Modal>
  </section>
</template>
