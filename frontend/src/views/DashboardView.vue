<script setup lang="ts">
import { onMounted } from 'vue'
import { useAppStore } from '@/stores/app'
import { getApiBaseUrl } from '@/services/api'

const store = useAppStore()
const apiBaseUrl = getApiBaseUrl()

onMounted(() => {
  void store.checkBackendHealth()
})
</script>

<template>
  <div class="dashboard">
    <header class="dashboard__header">
      <h1>Learner Dashboard</h1>
      <p class="subtitle">BRIDGE Adaptive Educational Environment</p>
    </header>

    <div class="grid">
      <section class="card">
        <h2>Backend Connectivity</h2>
        <p class="meta">API Base: <code>{{ apiBaseUrl }}</code></p>
        <p v-if="store.loadingHealth">Checking backend liveness...</p>
        <p v-else-if="store.health" class="status-ok">
          <span class="badge badge--ok">{{ store.health.status.toUpperCase() }}</span>
          {{ store.health.app_name }} ({{ store.health.environment }})
        </p>
        <p v-else-if="store.healthError" class="status-err">
          {{ store.healthError }}
        </p>
      </section>

      <section class="card">
        <h2>Quick Navigation</h2>
        <p class="meta">
          Upload study materials, explore ULR concepts, practise quizzes, and plan revision.
        </p>
      </section>
    </div>
  </div>
</template>

<style scoped>
.dashboard__header {
  margin-bottom: var(--space-6);
}

.dashboard__header h1 {
  margin: 0 0 var(--space-1);
  font-size: var(--text-2xl);
}

.subtitle {
  margin: 0;
  color: var(--color-text-muted);
}

.grid {
  display: grid;
  grid-template-columns: repeat(auto-fit, minmax(280px, 1fr));
  gap: var(--space-4);
}

.card h2 {
  margin: 0 0 var(--space-3);
  font-size: var(--text-lg);
}

.meta {
  font-size: var(--text-sm);
  color: var(--color-text-muted);
}

.status-ok {
  display: flex;
  align-items: center;
  gap: var(--space-2);
  font-size: var(--text-sm);
}

.status-err {
  color: var(--color-error);
  font-size: var(--text-sm);
}
</style>
