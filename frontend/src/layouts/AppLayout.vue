<script setup lang="ts">
import { computed, onMounted, ref, watch } from 'vue'
import { useRoute } from 'vue-router'
import {
  BookOpen, ChevronRight, CircleHelp, FileText, History, Menu, MessageSquare, Moon, Plus, Settings2, Sun, X,
} from '@lucide/vue'
import { api } from '../api'
import { messageOf } from '../api/client'
import BrandMark from '../components/BrandMark.vue'
import { useActivity, useAlerts, useAuth, useTheme } from '../stores'

const nav = [
  { name: 'chat', label: '智能问答', icon: MessageSquare },
  { name: 'knowledge', label: '我的知识库', icon: BookOpen },
  { name: 'documents', label: '文件管理', icon: FileText },
  { name: 'history', label: '历史对话', icon: History },
  { name: 'settings', label: '系统设置', icon: Settings2 },
]
const route = useRoute()
const auth = useAuth()
const theme = useTheme()
const activity = useActivity()
const alerts = useAlerts()
const drawer = ref(false)
const avatar = computed(() => Array.from(auth.user?.display_name || '学')[0])
watch(() => route.fullPath, () => { drawer.value = false })

onMounted(async () => {
  void activity.refresh()
  if (!auth.user) {
    try {
      auth.user = await api.profile()
    } catch (error) {
      if (auth.signedIn) alerts.show(messageOf(error), true)
    }
  }
})
</script>

<template>
  <div class="app-shell" @keydown.esc="drawer = false">
    <button v-if="drawer" class="sidebar-backdrop" aria-label="关闭导航" @click="drawer = false"></button>
    <aside class="sidebar" :class="{ 'sidebar-open': drawer }" aria-label="主导航">
      <div class="sidebar-top">
        <RouterLink class="brand" :to="{ name: 'chat', params: { id: '' } }">
          <BrandMark /><strong>Nexus<span>AI</span></strong>
        </RouterLink>
        <button class="icon-button mobile-only" aria-label="关闭导航" @click="drawer = false"><X :size="21" /></button>
      </div>
      <RouterLink class="button primary new-chat" :to="{ name: 'chat', params: { id: '' } }" @click="drawer = false; activity.chatReset++">
        <Plus :size="19" />新建对话
      </RouterLink>
      <nav class="nav-group">
        <div class="rail-label">工作空间</div>
        <RouterLink v-for="item in nav" :key="item.name" :to="{ name: item.name, params: item.name === 'chat' ? { id: '' } : {} }"
          class="nav-link" :class="{ 'nav-current': route.name === item.name }">
          <component :is="item.icon" :size="17" :stroke-width="1.75" />
          <span>{{ item.label }}</span>
        </RouterLink>
      </nav>

      <div v-if="activity.recent.length" class="recent-group">
        <div class="rail-label">最近对话</div>
        <RouterLink v-for="item in activity.recent" :key="item.id" class="recent-link"
          :class="{ 'recent-current': route.params.id === item.id }" :to="{ name: 'chat', params: { id: item.id } }">
          <MessageSquare :size="13" /><span>{{ item.title }}</span>
        </RouterLink>
      </div>

      <div class="sidebar-bottom">
        <button class="nav-link theme-toggle" type="button" @click="theme.toggle">
          <Sun v-if="theme.theme === 'dark'" :size="17" /><Moon v-else :size="17" />
          <span>{{ theme.theme === 'dark' ? '浅色模式' : '深色模式' }}</span>
        </button>
        <RouterLink class="user-link" :to="{ name: 'profile' }">
          <span class="avatar">{{ avatar }}</span>
          <span class="user-text"><strong>{{ auth.user?.display_name || '个人中心' }}</strong><small>{{ auth.user?.email || '我的账户' }}</small></span>
          <ChevronRight :size="15" />
        </RouterLink>
      </div>
    </aside>

    <div class="workspace">
      <header class="workspace-header">
        <div class="breadcrumb">
          <button class="icon-button mobile-only" aria-label="打开导航" :aria-expanded="drawer" @click="drawer = true"><Menu :size="21" /></button>
          <span class="breadcrumb-root">工作空间</span><ChevronRight class="breadcrumb-chevron" :size="15" />
          <strong>{{ route.meta.title }}</strong>
        </div>
        <div class="header-actions">
          <div id="page-tools"></div>
          <RouterLink class="icon-button help-button" :to="{ name: 'settings', hash: '#privacy' }" aria-label="使用说明与数据隐私" title="使用说明与数据隐私"><CircleHelp :size="19" /></RouterLink>
        </div>
      </header>
      <main class="workspace-main">
        <RouterView />
      </main>
    </div>
  </div>
</template>
