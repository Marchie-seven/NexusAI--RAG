<script setup lang="ts">
import { onMounted, ref } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { ArrowRight, BookOpen, Clock3, FileText, FolderOpen, LoaderCircle, Pencil, Plus, Trash2 } from '@lucide/vue'
import { api } from '../api'
import { messageOf } from '../api/client'
import ConfirmDialog from '../components/ConfirmDialog.vue'
import EmptyState from '../components/EmptyState.vue'
import Modal from '../components/Modal.vue'
import Pagination from '../components/Pagination.vue'
import { dateText, timeText } from '../composables/format'
import { useActivity, useAlerts } from '../stores'
import type { KnowledgeBase } from '../types'

const route = useRoute()
const router = useRouter()
const alerts = useAlerts()
const activity = useActivity()
const items = ref<KnowledgeBase[]>([])
const loading = ref(false)
const busy = ref(false)
const error = ref('')
const page = ref(1)
const total = ref(0)
const editing = ref<KnowledgeBase | 'new' | null>(null)
const detail = ref<KnowledgeBase | null>(null)
const removing = ref<KnowledgeBase | null>(null)
const name = ref('')
const description = ref('')
const formError = ref('')
let request = 0

async function load(target = page.value) {
  const id = ++request
  loading.value = true
  error.value = ''
  try {
    const result = await api.knowledge(target, 12)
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

function edit(kb?: KnowledgeBase) {
  editing.value = kb || 'new'
  name.value = kb?.name || ''
  description.value = kb?.description || ''
  formError.value = ''
}

onMounted(() => {
  void load()
  if (route.query.create === '1') {
    edit()
    void router.replace({ name: 'knowledge' })
  }
})

async function save() {
  if (!editing.value || busy.value || !name.value.trim()) return
  busy.value = true
  formError.value = ''
  try {
    const body = { name: name.value, description: description.value }
    if (editing.value === 'new') {
      const kb = await api.createKnowledge(body)
      activity.activeKnowledge = kb.id
      alerts.show('知识库已创建。')
    } else {
      await api.updateKnowledge(editing.value.id, body)
      alerts.show('知识库已更新。')
    }
    editing.value = null
    await load(1)
  } catch (cause) {
    formError.value = messageOf(cause)
  } finally {
    busy.value = false
  }
}

async function openDetails(kb: KnowledgeBase) {
  try {
    detail.value = await api.getKnowledge(kb.id)
  } catch (cause) {
    alerts.show(messageOf(cause), true)
  }
}

async function remove() {
  if (!removing.value || busy.value) return
  busy.value = true
  try {
    const result = await api.deleteKnowledge(removing.value.id)
    if (activity.activeKnowledge === removing.value.id) activity.activeKnowledge = ''
    removing.value = null
    alerts.show(result.cleanup_pending ? '知识库已移除，后台正在清理关联资料。' : '知识库及关联资料已删除。')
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
      <div><h1>我的知识库</h1><p>为课程、阅读或研究建立独立知识库。</p></div>
      <button class="button primary" @click="edit()"><Plus :size="18" />新建知识库</button>
    </div>
    <EmptyState v-if="loading && !items.length" loading />
    <EmptyState v-else-if="error" title="知识库加载失败" :text="error" error><button class="button secondary" @click="load()">重试</button></EmptyState>
    <EmptyState v-else-if="!items.length" title="还没有知识库" text="创建知识库后，即可上传学习资料。">
      <template #icon><BookOpen :size="27" /></template>
      <button class="button primary" @click="edit()"><Plus :size="17" />创建知识库</button>
    </EmptyState>
    <div v-else class="knowledge-grid" :aria-busy="loading">
      <article v-for="item in items" :key="item.id" class="kb-card">
        <div class="kb-card-top">
          <span class="tile-icon"><BookOpen :size="23" :stroke-width="1.65" /></span>
          <div class="row-actions">
            <button class="icon-button small" :aria-label="'编辑 ' + item.name" title="编辑知识库" @click="edit(item)"><Pencil :size="16" /></button>
            <button class="icon-button small danger-hover" :aria-label="'删除 ' + item.name" title="删除知识库" @click="removing = item"><Trash2 :size="16" /></button>
          </div>
        </div>
        <button class="kb-name" @click="openDetails(item)">{{ item.name }}</button>
        <p>{{ item.description || '暂无描述' }}</p>
        <div class="kb-meta">
          <span><FileText :size="15" /> {{ item.file_count }} 个文件</span>
          <span><Clock3 :size="15" /> {{ dateText(item.created_at) }} 创建</span>
        </div>
        <div class="kb-card-foot">
          <span>更新于 {{ timeText(item.updated_at) }}</span>
          <RouterLink :to="{ name: 'documents', query: { kb: item.id } }" class="text-link">
            查看文件 <ArrowRight :size="15" />
          </RouterLink>
        </div>
      </article>
    </div>
    <Pagination :page="page" :total="total" :size="12" :disabled="loading" @change="load" />

    <Modal v-if="editing" :title="editing === 'new' ? '新建知识库' : '编辑知识库'" :locked="busy" @close="editing = null">
      <form id="knowledge-form" class="form-stack" @submit.prevent="save">
        <label class="field">知识库名称<input v-model.trim="name" required maxlength="100" autofocus placeholder="例如：计算机网络"></label>
        <label class="field">描述 <span class="muted">（可选）</span><textarea v-model.trim="description" rows="4" maxlength="1000" placeholder="记录这组资料的用途"></textarea></label>
        <p v-if="formError" class="inline-error" role="alert">{{ formError }}</p>
      </form>
      <template #footer>
        <button class="button secondary" :disabled="busy" @click="editing = null">取消</button>
        <button class="button primary" form="knowledge-form" type="submit" :disabled="busy || !name"><LoaderCircle v-if="busy" class="spin" :size="16" />保存</button>
      </template>
    </Modal>
    <Modal v-if="detail" :title="detail.name" @close="detail = null">
      <p class="muted preserved">{{ detail.description || '暂无描述' }}</p>
      <dl class="detail-list">
        <div><dt>已就绪文件</dt><dd>{{ detail.completed_count }} / {{ detail.file_count }}</dd></div>
        <div><dt>创建时间</dt><dd>{{ timeText(detail.created_at) }}</dd></div>
        <div><dt>更新时间</dt><dd>{{ timeText(detail.updated_at) }}</dd></div>
      </dl>
      <template #footer>
        <RouterLink class="button primary" :to="{ name: 'documents', query: { kb: detail.id } }"><FolderOpen :size="17" />管理文件</RouterLink>
      </template>
    </Modal>
    <ConfirmDialog v-if="removing" title="删除知识库" :description="'确定删除「' + removing.name + '」？其原始文件、文本切片和向量将一并清理。'" :busy="busy" @close="removing = null" @confirm="remove" />
  </section>
</template>
