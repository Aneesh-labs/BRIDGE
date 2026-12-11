<script setup lang="ts">
import { ref } from 'vue'
import { useAppStore } from '@/stores/app'

const store = useAppStore()
const isDragging = ref(false)
const fileInput = ref<HTMLInputElement | null>(null)

function triggerBrowse(): void {
  fileInput.value?.click()
}

async function handleFiles(files: FileList | null): Promise<void> {
  if (!files || files.length === 0) return
  const file = files[0]
  await store.uploadNewMaterial(file)
  if (fileInput.value) {
    fileInput.value.value = ''
  }
}

function onDrop(event: DragEvent): void {
  isDragging.value = false
  void handleFiles(event.dataTransfer?.files ?? null)
}

function formatBytes(bytes: number): string {
  if (bytes < 1024) return `${bytes} B`
  if (bytes < 1024 * 1024) return `${(bytes / 1024).toFixed(1)} KB`
  return `${(bytes / (1024 * 1024)).toFixed(2)} MB`
}
</script>

<template>
  <div class="materials-page">
    <header class="page-head">
      <div>
        <p class="eyebrow">Layer 1 · Original Material</p>
        <h1>My Materials</h1>
        <p class="lead">
          Upload study documents to preserve originals and extract Universal Learning Representation (ULR) concepts.
        </p>
      </div>
      <div class="formats-row" aria-label="Supported formats">
        <span class="badge">PDF</span>
        <span class="badge">DOCX</span>
        <span class="badge">TXT</span>
        <span class="badge">MD</span>
        <span class="badge">PNG / JPEG</span>
      </div>
    </header>

    <div v-if="!store.isAuthenticated" class="auth-banner card" role="status">
      <div>
        <strong>Sign in required for uploads</strong>
        <p>Material uploads are authenticated per learner account so ownership and provenance remain isolated.</p>
      </div>
      <RouterLink to="/login" class="btn btn--primary btn--sm">Sign in</RouterLink>
    </div>

    <section
      class="dropzone card"
      :class="{ 'dropzone--active': isDragging }"
      @dragover.prevent="isDragging = true"
      @dragleave.prevent="isDragging = false"
      @drop.prevent="onDrop"
    >
      <input
        ref="fileInput"
        type="file"
        class="sr-only"
        accept=".pdf,.docx,.txt,.md,.png,.jpg,.jpeg"
        aria-label="Choose a study material file to upload"
        @change="handleFiles(($event.target as HTMLInputElement).files)"
      />
      <div class="dropzone__icon" aria-hidden="true">
        <svg width="32" height="32" viewBox="0 0 24 24" fill="none">
          <path d="M12 16V4M7 9l5-5 5 5" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" />
          <path d="M4 16v3a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2v-3" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" />
        </svg>
      </div>
      <h2>Drop your study material here</h2>
      <p class="dropzone__sub">
        Supports PDF, DOCX, TXT, Markdown, PNG, and JPEG. Files are hashed (SHA-256) and stored safely.
      </p>
      <button
        type="button"
        class="btn btn--primary"
        :disabled="store.uploadingMaterial"
        @click="triggerBrowse"
      >
        {{ store.uploadingMaterial ? 'Uploading & Extracting...' : 'Choose File' }}
      </button>
      <p v-if="store.uploadError" class="dropzone__err" role="alert">{{ store.uploadError }}</p>
    </section>

    <section class="card">
      <div class="table-head">
        <h2>Uploaded Materials ({{ store.materials.length }})</h2>
      </div>

      <p v-if="store.materials.length === 0" class="empty-msg">
        No materials uploaded in this browser session yet.
      </p>

      <div v-else class="table-wrap">
        <table class="materials-table">
          <thead>
            <tr>
              <th>Filename</th>
              <th>Format</th>
              <th>Size</th>
              <th>Status</th>
              <th>ULR Concepts</th>
              <th>Action</th>
            </tr>
          </thead>
          <tbody>
            <tr v-for="item in store.materials" :key="item.source_id">
              <td class="cell-name">{{ item.filename }}</td>
              <td><span class="badge badge--accent">{{ item.format.toUpperCase() }}</span></td>
              <td>{{ formatBytes(item.size_bytes) }}</td>
              <td>
                <span class="badge" :class="item.status === 'processed' ? 'badge--ok' : ''">
                  {{ item.status }}
                </span>
              </td>
              <td>{{ item.ulr_concept_count }}</td>
              <td>
                <button
                  type="button"
                  class="btn btn--secondary btn--sm"
                  @click="store.refreshMaterialStatus(item.source_id)"
                >
                  Refresh
                </button>
              </td>
            </tr>
          </tbody>
        </table>
      </div>
    </section>
  </div>
</template>

<style scoped>
.materials-page {
  display: flex;
  flex-direction: column;
  gap: var(--space-6);
}

.page-head {
  display: flex;
  align-items: flex-end;
  justify-content: space-between;
  flex-wrap: wrap;
  gap: var(--space-4);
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
  max-width: 60ch;
}

.formats-row {
  display: flex;
  flex-wrap: wrap;
  gap: var(--space-2);
}

.auth-banner {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: var(--space-4);
  background: var(--color-warning-soft);
  border-color: var(--color-accent);
}

.auth-banner p {
  margin: 0.2rem 0 0;
  font-size: var(--text-xs);
  color: var(--color-text-muted);
}

.dropzone {
  text-align: center;
  padding: var(--space-10) var(--space-6);
  border: 2px dashed var(--color-border-strong);
  background: var(--color-surface);
  transition:
    border-color var(--duration-fast) var(--ease-standard),
    background-color var(--duration-fast) var(--ease-standard);
}

.dropzone--active {
  border-color: var(--color-primary);
  background: var(--color-primary-soft);
}

.dropzone__icon {
  color: var(--color-primary);
  margin-bottom: var(--space-2);
}

.dropzone h2 {
  margin: 0 0 var(--space-1);
  font-size: var(--text-lg);
}

.dropzone__sub {
  margin: 0 0 var(--space-4);
  font-size: var(--text-sm);
  color: var(--color-text-muted);
}

.dropzone__err {
  margin: var(--space-3) 0 0;
  color: var(--color-error);
  font-size: var(--text-sm);
  font-weight: 500;
}

.table-head h2 {
  margin: 0 0 var(--space-4);
  font-size: var(--text-lg);
}

.empty-msg {
  margin: 0;
  font-size: var(--text-sm);
  color: var(--color-text-muted);
}

.table-wrap {
  overflow-x: auto;
}

.materials-table {
  width: 100%;
  border-collapse: collapse;
  font-size: var(--text-sm);
}

.materials-table th,
.materials-table td {
  text-align: left;
  padding: var(--space-3) var(--space-3);
  border-bottom: 1px solid var(--color-border);
}

.materials-table th {
  font-size: var(--text-xs);
  color: var(--color-text-subtle);
  text-transform: uppercase;
  letter-spacing: 0.04em;
}

.cell-name {
  font-weight: 600;
}
</style>
