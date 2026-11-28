<script setup lang="ts">
import { onBeforeUnmount, onMounted } from 'vue'
import { CheckCircle2, CircleAlert, X } from '@lucide/vue'
import { useRoute, useRouter } from 'vue-router'
import { useAlerts, useAuth, useTheme } from './stores'

const router = useRouter()
const route = useRoute()
const alerts = useAlerts()
const auth = useAuth()
useTheme()

function unauthorized() {
  auth.clear()
  alerts.show('登录已失效，请重新登录。', true)
  void router.replace({ name: 'login', query: { next: route.fullPath } })
}

onMounted(() => window.addEventListener('nexusai:unauthorized', unauthorized))
onBeforeUnmount(() => window.removeEventListener('nexusai:unauthorized', unauthorized))
</script>

<template>
  <RouterView />
  <div class="toast-list" aria-live="polite">
    <div v-for="notice in alerts.notices" :key="notice.id" class="toast" :class="{ 'toast-error': notice.error }">
      <CircleAlert v-if="notice.error" :size="18" />
      <CheckCircle2 v-else :size="18" />
      <span>{{ notice.text }}</span>
      <button class="icon-button small" aria-label="关闭通知" @click="alerts.dismiss(notice.id)"><X :size="15" /></button>
    </div>
  </div>
</template>
