<script setup lang="ts">
import { Sparkles } from '@lucide/vue'
withDefaults(defineProps<{ size?: number }>(), { size: 20 })
</script>

<template>
  <span class="brand-mark" aria-hidden="true"><Sparkles :size="size" :stroke-width="1.9" /></span>
</template>
