<script setup lang="ts">
import { computed } from 'vue'
import KatexFormula from '@/components/KatexFormula.vue'

const props = defineProps<{
  text: string
}>()

interface Segment {
  kind: 'text' | 'inline' | 'display'
  value: string
}

const segments = computed<Segment[]>(() => {
  const input = props.text || ''
  const out: Segment[] = []
  const regex = /\$\$([\s\S]+?)\$\$|\$([^$\n]+?)\$/g
  let lastIndex = 0
  let match: RegExpExecArray | null

  while ((match = regex.exec(input)) !== null) {
    if (match.index > lastIndex) {
      out.push({ kind: 'text', value: input.slice(lastIndex, match.index) })
    }
    if (match[1] !== undefined) {
      out.push({ kind: 'display', value: match[1] })
    } else if (match[2] !== undefined) {
      out.push({ kind: 'inline', value: match[2] })
    }
    lastIndex = regex.lastIndex
  }
  if (lastIndex < input.length) {
    out.push({ kind: 'text', value: input.slice(lastIndex) })
  }
  return out
})
</script>

<template>
  <span class="rich-math">
    <template v-for="(seg, idx) in segments" :key="idx">
      <KatexFormula v-if="seg.kind === 'display'" :expression="seg.value" display-mode />
      <KatexFormula v-else-if="seg.kind === 'inline'" :expression="seg.value" />
      <template v-else>{{ seg.value }}</template>
    </template>
  </span>
</template>
