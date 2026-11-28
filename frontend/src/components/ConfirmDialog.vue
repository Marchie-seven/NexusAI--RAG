<script setup lang="ts">
import { LoaderCircle, Trash2 } from '@lucide/vue'
import Modal from './Modal.vue'

defineProps<{ title: string; description: string; busy?: boolean }>()
defineEmits<{ close: []; confirm: [] }>()
</script>

<template>
  <Modal :title="title" :locked="busy" @close="$emit('close')">
    <p class="muted">{{ description }}</p>
    <template #footer>
      <button type="button" autofocus class="button secondary" :disabled="busy" @click="$emit('close')">取消</button>
      <button type="button" class="button danger" :disabled="busy" @click="$emit('confirm')">
        <LoaderCircle v-if="busy" class="spin" :size="16" /><Trash2 v-else :size="16" />确认删除
      </button>
    </template>
  </Modal>
</template>
