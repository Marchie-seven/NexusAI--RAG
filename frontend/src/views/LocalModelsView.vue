<script setup lang="ts">
import { computed, onMounted, ref } from 'vue'
import { ArrowLeft, Cpu, Database, RefreshCw } from '@lucide/vue'
import { api } from '../api'
import { messageOf } from '../api/client'
import EmptyState from '../components/EmptyState.vue'
import { fileSize, timeText } from '../composables/format'
import type { LocalModelStatus } from '../types'

const snapshot = ref<LocalModelStatus>()
const loading = ref(false)
const error = ref('')
const unavailable = '暂不可用'
const running = computed(() => new Map(snapshot.value?.running?.map(model => [model.name, model])))
const bytes = (value: number | null | undefined) => value == null ? unavailable : fileSize(value)
const ms = (value: number | null | undefined) => value == null ? unavailable : value.toLocaleString() + ' ms'
const number = (value: number | null | undefined) => value == null ? unavailable : value.toLocaleString()
const thinking = { toggle: '可开关', required: '始终思考', unsupported: '不支持', unknown: '暂不可用' }

async function refresh(reload = false) {
  if (loading.value) return
  loading.value = true
  error.value = ''
  try {
    snapshot.value = await api.modelStatus(reload)
  } catch (cause) {
    error.value = messageOf(cause)
  } finally {
    loading.value = false
  }
}

onMounted(() => { void refresh() })
</script>

<template>
  <section class="page-view narrow-page local-models">
    <div class="page-heading">
      <div><h1>本地模型管理</h1><p>查看 Ollama 当前状态和本账号最近一次生成的指标。</p></div>
      <button type="button" class="button secondary" :disabled="loading" @click="refresh(true)">
        <RefreshCw :size="16" :class="{ spin: loading }" /> 刷新
      </button>
    </div>
    <RouterLink class="text-link model-back" :to="{ name: 'settings' }"><ArrowLeft :size="16" /> 系统设置</RouterLink>
    <EmptyState v-if="loading && !snapshot" loading title="读取 Ollama 状态" />
    <p v-if="error" class="inline-error" role="alert">{{ error }}</p>
    <template v-if="snapshot">
      <section class="settings-card">
        <div class="settings-title"><Cpu :size="20" /><h2>Ollama 服务</h2></div>
        <p>{{ snapshot.connected ? '已连接' : '暂无法连接' }}<span v-if="snapshot.version"> · {{ snapshot.version }}</span></p>
        <p v-if="snapshot.error" class="inline-error">{{ snapshot.error }}</p>
      </section>
      <section class="settings-card">
        <div class="settings-title"><Database :size="20" /><h2>已安装模型</h2></div>
        <p v-if="!snapshot.models.length" class="muted">{{ snapshot.connected ? '暂无本地模型' : unavailable }}</p>
        <ul v-else class="model-list">
          <li v-for="model in snapshot.models" :key="model.name">
            <strong>{{ model.name }}</strong>
            <div class="muted">
              {{ model.chat ? '对话' : model.embedding ? '向量化' : '其他' }} · {{ model.parameter_size || unavailable }} · 文件 {{ bytes(model.size_bytes) }}
              <template v-if="model.chat"> · 思考{{ thinking[model.thinking] }}</template>
            </div>
            <div class="muted">
              {{ snapshot.running == null ? unavailable : running.has(model.name) ? '已加载' : '未加载' }}
              <template v-if="running.has(model.name)">
                · 上下文 {{ number(running.get(model.name)?.context_tokens) }} token
                · 加载占用 {{ bytes(running.get(model.name)?.memory_bytes) }}
                · 显存 {{ bytes(running.get(model.name)?.vram_bytes) }}
              </template>
            </div>
            <template v-if="running.has(model.name)">
              <small v-if="running.get(model.name)?.memory_bytes && running.get(model.name)?.vram_bytes != null" class="muted">
                估算内存分配 · CPU {{ bytes(Math.max(0, running.get(model.name)!.memory_bytes! - running.get(model.name)!.vram_bytes!)) }}
                · GPU {{ bytes(running.get(model.name)?.vram_bytes) }}
              </small>
              <small v-else class="muted">CPU/GPU 内存分配 · {{ unavailable }}</small>
            </template>
          </li>
        </ul>
        <small class="muted">CPU/GPU 实时利用率 · {{ unavailable }}</small>
      </section>
      <section class="settings-card">
        <div class="settings-title"><h2>最近生成</h2></div>
        <p v-if="!snapshot.last_generation" class="muted">{{ unavailable }}</p>
        <template v-else>
          <p class="muted">{{ snapshot.last_generation.model || unavailable }}<template v-if="snapshot.last_generated_at"> · {{ timeText(snapshot.last_generated_at) }}</template></p>
          <dl class="metrics-grid">
            <div><dt>总耗时</dt><dd>{{ ms(snapshot.last_generation.elapsed_ms) }}</dd></div>
            <div><dt>模型耗时</dt><dd>{{ ms(snapshot.last_generation.model_ms) }}</dd></div>
            <div><dt>模型加载</dt><dd>{{ ms(snapshot.last_generation.load_ms) }}</dd></div>
            <div><dt>模型首段答案</dt><dd>{{ ms(snapshot.last_generation.first_answer_ms) }}</dd></div>
            <div><dt>文档检索</dt><dd>{{ ms(snapshot.last_generation.retrieval_ms) }}</dd></div>
            <div><dt>生成速度</dt><dd>{{ number(snapshot.last_generation.tokens_per_second) }}<template v-if="snapshot.last_generation.tokens_per_second != null"> token/s</template></dd></div>
            <div><dt>输入 Token</dt><dd>{{ number(snapshot.last_generation.prompt_tokens) }}</dd></div>
            <div><dt>输出 Token</dt><dd>{{ number(snapshot.last_generation.output_tokens) }}</dd></div>
          </dl>
        </template>
      </section>
    </template>
  </section>
</template>
