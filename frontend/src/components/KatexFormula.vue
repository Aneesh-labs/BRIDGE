<script setup lang="ts">
import katex from 'katex'
import { computed } from 'vue'

const props = withDefaults(
  defineProps<{
    expression: string
    displayMode?: boolean
  }>(),
  {
    displayMode: false,
  },
)

function sanitizeLatex(raw: string): string {
  let s = (raw || '').trim()
  if (s.startsWith('$$') && s.endsWith('$$') && s.length > 4) {
    s = s.slice(2, -2).trim()
  } else if (s.startsWith('$') && s.endsWith('$') && s.length > 2) {
    s = s.slice(1, -1).trim()
  } else if (s.startsWith('\\(') && s.endsWith('\\)') && s.length > 4) {
    s = s.slice(2, -2).trim()
  } else if (s.startsWith('\\[') && s.endsWith('\\]') && s.length > 4) {
    s = s.slice(2, -2).trim()
  }
  return s
}

const renderedHtml = computed(() => {
  const clean = sanitizeLatex(props.expression)
  if (!clean) return ''
  return katex.renderToString(clean, {
    displayMode: props.displayMode,
    throwOnError: false,
    strict: false,
  })
})
</script>

<template>
  <span
    class="katex-wrapper"
    :class="{ 'katex-wrapper--display': displayMode }"
    v-html="renderedHtml"
  />
</template>

<style scoped>
.katex-wrapper {
  display: inline;
  vertical-align: baseline;
}

.katex-wrapper--display {
  display: block;
  max-width: 100%;
  padding: var(--space-3) var(--space-4);
  margin: var(--space-3) 0;
  background: var(--color-surface-subtle);
  border: 1px solid var(--color-border);
  border-radius: var(--radius-sm);
  overflow-x: auto;
  overflow-y: hidden;
}
</style>
