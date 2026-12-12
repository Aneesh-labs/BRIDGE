<script setup lang="ts">
import { onMounted, ref } from 'vue'
import { useRoute } from 'vue-router'
import AIModelHubSection from '@/components/ai-hub/AIModelHubSection.vue'
import { getApiBaseUrl } from '@/services/api'
import { useAppStore } from '@/stores/app'

const route = useRoute()
const store = useAppStore()
const apiBaseUrl = getApiBaseUrl()
const settingsTab = ref<'account' | 'ai'>(route.query.tab === 'ai' ? 'ai' : 'account')

async function refreshDiagnostics(): Promise<void> {
  await Promise.all([store.checkBackendHealth(), store.checkBackendReadiness()])
}

onMounted(() => {
  void refreshDiagnostics()
})
</script>

<template>
  <div class="settings-page">
    <header class="page-head">
      <p class="eyebrow">Workspace Configuration</p>
      <h1>Settings</h1>
      <p class="lead">Manage your account, AI provider connections, model routing, and diagnostics.</p>
    </header>

    <div class="settings-top-tabs" role="tablist" aria-label="Settings sections">
      <button
        type="button"
        role="tab"
        :aria-selected="settingsTab === 'account'"
        class="btn btn--sm"
        :class="settingsTab === 'account' ? 'btn--primary' : 'btn--secondary'"
        @click="settingsTab = 'account'"
      >
        Account &amp; Diagnostics
      </button>
      <button
        type="button"
        role="tab"
        :aria-selected="settingsTab === 'ai'"
        class="btn btn--sm"
        :class="settingsTab === 'ai' ? 'btn--primary' : 'btn--secondary'"
        @click="settingsTab = 'ai'"
      >
        AI &amp; Models
      </button>
    </div>

    <AIModelHubSection v-if="settingsTab === 'ai'" />

    <div v-else class="settings-grid">
      <section class="card">
        <h2>Learner Account</h2>
        <div v-if="store.isAuthenticated && store.user" class="kv-list">
          <div class="kv"><span>Name</span><strong>{{ store.user.display_name }}</strong></div>
          <div class="kv"><span>Email</span><strong>{{ store.user.email }}</strong></div>
          <div class="kv"><span>Status</span><span class="badge badge--ok">{{ store.user.account_status }}</span></div>
          <button type="button" class="btn btn--secondary btn--sm" @click="store.logout()">Sign out</button>
        </div>
        <div v-else class="empty-account">
          <p>You are browsing as a guest learner.</p>
          <div class="btn-row">
            <RouterLink to="/login" class="btn btn--primary btn--sm">Sign in</RouterLink>
            <RouterLink to="/register" class="btn btn--secondary btn--sm">Register</RouterLink>
          </div>
        </div>
      </section>

      <section class="card">
        <div class="diag-head">
          <h2>Backend Diagnostics</h2>
          <button type="button" class="btn btn--secondary btn--sm" @click="refreshDiagnostics">
            Re-check
          </button>
        </div>
        <div class="kv-list">
          <div class="kv"><span>API Base URL</span><code>{{ apiBaseUrl }}</code></div>
          <div class="kv">
            <span>Liveness</span>
            <span class="badge" :class="store.health ? 'badge--ok' : 'badge--err'">
              {{ store.health ? store.health.status : 'unreachable' }}
            </span>
          </div>
          <div class="kv">
            <span>Database</span>
            <span class="badge" :class="store.readiness?.database === 'connected' ? 'badge--ok' : 'badge--warn'">
              {{ store.readiness?.database || 'unknown' }}
            </span>
          </div>
        </div>
      </section>
    </div>
  </div>
</template>

<style scoped>
.settings-page {
  display: flex;
  flex-direction: column;
  gap: var(--space-6);
}

.eyebrow {
  margin: 0 0 0.25rem;
  font-size: var(--text-xs);
  font-weight: 600;
  color: var(--color-primary);
  text-transform: uppercase;
  letter-spacing: 0.05em;
}

.page-head h1 {
  margin: 0 0 0.25rem;
  font-size: var(--text-2xl);
}

.lead {
  margin: 0;
  color: var(--color-text-muted);
  font-size: var(--text-sm);
}

.settings-grid {
  display: grid;
  grid-template-columns: repeat(auto-fit, minmax(300px, 1fr));
  gap: var(--space-6);
}

.settings-grid h2 {
  margin: 0 0 var(--space-4);
  font-size: var(--text-lg);
}

.diag-head {
  display: flex;
  align-items: center;
  justify-content: space-between;
  margin-bottom: var(--space-4);
}

.diag-head h2 {
  margin: 0;
}

.kv-list {
  display: flex;
  flex-direction: column;
  gap: var(--space-3);
  font-size: var(--text-sm);
}

.kv {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: var(--space-3);
  padding-bottom: var(--space-2);
  border-bottom: 1px solid var(--color-border);
}

.kv code {
  font-family: var(--font-mono);
  font-size: var(--text-xs);
  word-break: break-all;
}

.empty-account p {
  margin: 0 0 var(--space-4);
  font-size: var(--text-sm);
  color: var(--color-text-muted);
}

.btn-row,
.settings-top-tabs {
  display: flex;
  gap: var(--space-2);
  flex-wrap: wrap;
}
</style>
