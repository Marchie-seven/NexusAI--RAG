<script setup lang="ts">
import { BookOpen, ChevronDown, LoaderCircle } from '@lucide/vue'
import type { KnowledgeBase } from '../types'

const selected = defineModel<string>({ required: true })
defineProps<{ bases: KnowledgeBase[]; disabled?: boolean; loading?: boolean }>()
</script>

<template>
  <label class="knowledge-select" :class="{ 'select-disabled': disabled }">
    <LoaderCircle v-if="loading" :size="16" class="spin select-book" />
    <BookOpen v-else :size="16" class="select-book" />
    <span class="sr-only">知识库</span>
    <select v-model="selected" :disabled="disabled || loading">
      <option value="" disabled>选择知识库</option>
      <option v-for="base in bases" :key="base.id" :value="base.id">{{ base.name }}</option>
    </select>
    <ChevronDown :size="14" class="select-chevron" />
  </label>
</template>
