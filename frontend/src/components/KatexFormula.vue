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

const renderedHtml = computed(() =>
  katex.renderToString(props.expression, {
    displayMode: props.displayMode,
    throwOnError: false,
    strict: false,
  }),
)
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
