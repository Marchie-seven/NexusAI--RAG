<script setup lang="ts">
import { onMounted, ref, useId } from 'vue'
import { X } from '@lucide/vue'
const props = defineProps<{ title: string; wide?: boolean; locked?: boolean }>()
const emit = defineEmits<{ close: [] }>()
const dialog = ref<HTMLDialogElement | null>(null)
const titleId = useId()
onMounted(() => dialog.value?.showModal())
function close() {
  if (!props.locked) emit('close')
}
function backdrop(event: MouseEvent) {
  if (event.target !== dialog.value || !dialog.value) return
  const rect = dialog.value.getBoundingClientRect()
  if (event.clientX < rect.left || event.clientX > rect.right || event.clientY < rect.top || event.clientY > rect.bottom) close()
}
</script>

<template>
  <dialog ref="dialog" :class="{ wide }" class="modal" :aria-labelledby="titleId" @click="backdrop" @cancel.prevent="close">
    <header class="modal-header">
      <h2 :id="titleId">{{ title }}</h2>
      <button type="button" class="icon-button" aria-label="关闭" :disabled="locked" @click="close"><X :size="19" /></button>
    </header>
    <div class="modal-body"><slot /></div>
    <footer v-if="$slots.footer" class="modal-footer"><slot name="footer" /></footer>
  </dialog>
</template>
