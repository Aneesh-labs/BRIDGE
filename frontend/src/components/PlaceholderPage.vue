<script setup lang="ts">
defineProps<{
  title: string
  description: string
  stageNote: string
}>()
</script>

<template>
  <section class="card">
    <span class="badge">Stage 5.1 Foundation</span>
    <h1 class="heading">{{ title }}</h1>
    <p class="desc">{{ description }}</p>
    <p class="note">{{ stageNote }}</p>
  </section>
</template>

<style scoped>
.heading {
  margin: var(--space-3) 0 var(--space-2);
  font-size: var(--text-xl);
}

.desc {
  margin: 0 0 var(--space-3);
  color: var(--color-text);
}

.note {
  margin: 0;
  font-size: var(--text-sm);
  color: var(--color-text-muted);
}
</style>
