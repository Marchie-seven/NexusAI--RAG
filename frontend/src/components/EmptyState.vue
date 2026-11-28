<script setup lang="ts">
import { CircleAlert, Inbox, LoaderCircle } from '@lucide/vue'
defineProps<{ title?: string; text?: string; loading?: boolean; error?: boolean }>()
</script>

<template>
  <div class="empty-state" :role="error ? 'alert' : 'status'">
    <div class="empty-icon">
      <LoaderCircle v-if="loading" :size="24" class="spin" />
      <CircleAlert v-else-if="error" :size="24" />
      <slot v-else name="icon"><Inbox :size="24" /></slot>
    </div>
    <h3>{{ loading ? '正在加载' : title }}</h3>
    <p v-if="text">{{ text }}</p>
    <slot />
  </div>
</template>
