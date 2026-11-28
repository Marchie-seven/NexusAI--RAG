<script setup lang="ts">
import { computed } from 'vue'
import DOMPurify from 'dompurify'
import MarkdownIt from 'markdown-it'
import hljs from 'highlight.js/lib/common'

const props = defineProps<{ content: string }>()
const markdown = new MarkdownIt({
  html: false,
  linkify: false,
  breaks: true,
  highlight(source, language) {
    if (language && hljs.getLanguage(language)) {
      try {
        return hljs.highlight(source, { language, ignoreIllegals: true }).value
      } catch {
        return ''
      }
    }
    return ''
  },
})
markdown.disable('image')
const rendered = computed(() => DOMPurify.sanitize(markdown.render(props.content), {
  USE_PROFILES: { html: true },
  FORBID_TAGS: ['img', 'form', 'input', 'style'],
}))
</script>

<template>
  <div class="markdown" v-html="rendered"></div>
</template>
