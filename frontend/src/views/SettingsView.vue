<script setup lang="ts">
import { nextTick, onMounted, ref, watch } from 'vue'
import { useRoute } from 'vue-router'
import { Bot, Check, Cpu, Moon, ShieldCheck, Sun } from '@lucide/vue'
import { api } from '../api'
import { messageOf } from '../api/client'
import EmptyState from '../components/EmptyState.vue'
import { useTheme } from '../stores'
import type { ModelSettings } from '../types'

const route = useRoute()
const theme = useTheme()
const settings = ref<ModelSettings>()
const loading = ref(false)
const error = ref('')

async function refresh() {
  loading.value = true
  error.value = ''
  try {
    settings.value = await api.settings()
  } catch (cause) {
    error.value = messageOf(cause)
  } finally {
    loading.value = false
  }
}

watch(() => route.hash, async (hash) => {
  if (hash !== '#privacy') return
  await nextTick()
  document.getElementById('privacy')?.scrollIntoView({ block: 'start' })
}, { immediate: true })
onMounted(() => {
  void refresh()
})
</script>

<template>
  <section class="page-view narrow-page">
    <div class="page-heading"><div><h1>系统设置</h1><p>管理显示偏好，查看模型和资料使用方式。</p></div></div>
    <section class="settings-card">
      <div class="settings-title"><h2>本地模型</h2></div>
      <RouterLink class="text-link" :to="{ name: 'local-models' }">本地模型管理</RouterLink>
    </section>
    <section class="settings-card">
      <h2>外观</h2>
      <p class="muted">主题偏好保存在当前浏览器。</p>
      <div class="theme-options" role="group" aria-label="选择主题">
        <button class="theme-card" :class="{ 'theme-selected': theme.theme === 'dark' }" :aria-pressed="theme.theme === 'dark'" @click="theme.apply('dark')">
          <Moon :size="20" /><span>深色模式</span><Check v-if="theme.theme === 'dark'" :size="16" />
        </button>
        <button class="theme-card" :class="{ 'theme-selected': theme.theme === 'light' }" :aria-pressed="theme.theme === 'light'" @click="theme.apply('light')">
          <Sun :size="20" /><span>浅色模式</span><Check v-if="theme.theme === 'light'" :size="16" />
        </button>
      </div>
    </section>
    <section class="settings-card">
      <h2>模型配置</h2>
      <p class="muted">模型连接参数由服务端环境变量管理。</p>
      <EmptyState v-if="loading" loading />
      <EmptyState v-else-if="error" title="无法读取模型状态" :text="error" error>
        <button class="button secondary" @click="refresh">重试</button>
      </EmptyState>
      <div v-else-if="settings" class="model-list">
        <div><Bot :size="21" /><span><strong>对话模型</strong><small>{{ settings.llm_model || '还未指定模型' }}</small></span><span class="status-pill" :class="settings.llm_configured ? 'status-completed' : 'status-pending'"><i></i>{{ settings.llm_configured ? '配置已填写' : '待配置' }}</span></div>
        <div><Cpu :size="21" /><span><strong>Embedding 模型</strong><small>{{ settings.embedding_model || '还未指定模型' }}</small></span><span class="status-pill" :class="settings.embedding_configured ? 'status-completed' : 'status-pending'"><i></i>{{ settings.embedding_configured ? '配置已填写' : '待配置' }}</span></div>
      </div>
      <button v-if="settings && !loading && !error" class="text-link" type="button" @click="refresh">刷新配置状态</button>
    </section>
    <section id="privacy" class="settings-card privacy-card">
      <div class="settings-title"><ShieldCheck :size="21" /><h2>资料与隐私</h2></div>
      <p>使用第三方 AI API 时，上传资料的文本会发送给 Embedding 服务商进行向量化。提问时，检索到的片段、问题和必要的对话历史会发送给 LLM 服务商。生成总结时，文档文本会按需分段发送。</p>
      <p>分享资料前，请确认你有权上传，并检查是否包含个人信息或其他敏感资料。</p>
    </section>
  </section>
</template>
