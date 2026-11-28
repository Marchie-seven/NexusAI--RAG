<script setup lang="ts">
import { ArrowLeft, ArrowRight } from '@lucide/vue'
defineProps<{ page: number; total: number; size?: number; disabled?: boolean }>()
defineEmits<{ change: [value: number] }>()
</script>

<template>
  <nav v-if="total > (size ?? 20)" class="pagination" aria-label="分页">
    <span>共 {{ total }} 项 · 第 {{ page }} / {{ Math.ceil(total / (size ?? 20)) }} 页</span>
    <button class="icon-button" aria-label="上一页" :disabled="disabled || page < 2" @click="$emit('change', page - 1)"><ArrowLeft :size="17" /></button>
    <button class="icon-button" aria-label="下一页" :disabled="disabled || page * (size ?? 20) >= total" @click="$emit('change', page + 1)"><ArrowRight :size="17" /></button>
  </nav>
</template>
