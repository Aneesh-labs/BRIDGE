<script setup lang="ts">
import { onMounted, ref } from 'vue'
import { useAppStore, type MaterialItem } from '@/stores/app'

const MAX_UPLOAD_BYTES = 25 * 1024 * 1024
const ALLOWED_EXTENSIONS = ['.pdf', '.docx', '.txt', '.md', '.png', '.jpg', '.jpeg']

const store = useAppStore()
const isDragging = ref(false)
const fileInput = ref<HTMLInputElement | null>(null)
const validationError = ref<string | null>(null)
const selectedMaterial = ref<MaterialItem | null>(null)

function triggerBrowse(): void {
  fileInput.value?.click()
}

function validateClientFile(file: File): string | null {
  const lower = file.name.toLowerCase()
  const hasAllowedExt = ALLOWED_EXTENSIONS.some((ext) => lower.endsWith(ext))
  if (!hasAllowedExt) {
    return `Unsupported file type. Allowed formats: ${ALLOWED_EXTENSIONS.join(', ')}.`
  }
  if (file.size === 0) {
    return 'Cannot upload an empty file.'
  }
  if (file.size > MAX_UPLOAD_BYTES) {
    return 'File size exceeds the 25 MB backend limit.'
  }
  return null
}

async function handleFiles(files: FileList | null): Promise<void> {
  validationError.value = null
  if (!files || files.length === 0) return
  const file = files[0]
  const err = validateClientFile(file)
  if (err) {
    validationError.value = err
    return
  }

  const uploaded = await store.uploadNewMaterial(file)
  if (uploaded) {
    selectedMaterial.value = uploaded
  }
  if (fileInput.value) {
    fileInput.value.value = ''
  }
}

function onDrop(event: DragEvent): void {
  isDragging.value = false
  void handleFiles(event.dataTransfer?.files ?? null)
}

async function openDetails(item: MaterialItem): Promise<void> {
  selectedMaterial.value = item
  const refreshed = await store.refreshMaterialStatus(item.source_id)
  if (refreshed) {
    selectedMaterial.value = refreshed
  }
}

function formatBytes(bytes: number): string {
  if (bytes < 1024) return `${bytes} B`
  if (bytes < 1024 * 1024) return `${(bytes / 1024).toFixed(1)} KB`
  return `${(bytes / (1024 * 1024)).toFixed(2)} MB`
}

function formatDate(iso: string): string {
  try {
    return new Intl.DateTimeFormat('en-US', {
      month: 'short',
      day: 'numeric',
      year: 'numeric',
    }).format(new Date(iso))
  } catch {
    return iso
  }
}

onMounted(() => {
  if (store.isAuthenticated) {
    void store.loadMaterials()
  }
})
</script>

<template>
  <div class="materials-page">
    <header class="page-head">
      <div>
        <p class="eyebrow">Layer 1 · Original Material</p>
        <h1>My Materials</h1>
        <p class="lead">
          Upload study documents to preserve originals and extract Universal Learning Representation (ULR) segments.
        </p>
      </div>
      <div class="formats-row" aria-label="Supported formats">
        <span class="badge">PDF</span>
        <span class="badge">DOCX</span>
        <span class="badge">TXT</span>
        <span class="badge">MD</span>
        <span class="badge">PNG / JPEG</span>
        <span class="badge badge--accent">Max 25 MB</span>
      </div>
    </header>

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
        Supports PDF, DOCX, TXT, Markdown, PNG, and JPEG up to 25 MB. Files are validated, hashed, and persisted to your account.
      </p>
      <button
        type="button"
        class="btn btn--primary"
        :disabled="store.uploadingMaterial"
        @click="triggerBrowse"
      >
        {{ store.uploadingMaterial ? 'Uploading & Processing...' : 'Choose File' }}
      </button>
      <p v-if="validationError || store.uploadError" class="dropzone__err" role="alert">
        {{ validationError || store.uploadError }}
      </p>
    </section>

    <section class="card">
      <div class="table-head">
        <h2>Uploaded Materials ({{ store.materials.length }})</h2>
        <button
          type="button"
          class="btn btn--secondary btn--sm"
          :disabled="store.loadingMaterials"
          @click="store.loadMaterials()"
        >
          {{ store.loadingMaterials ? 'Refreshing...' : 'Refresh List' }}
        </button>
      </div>

      <p v-if="store.materialsError" class="dropzone__err" role="alert">{{ store.materialsError }}</p>

      <div v-if="store.loadingMaterials && store.materials.length === 0" class="skeleton-list">
        <div class="skeleton" style="height: 36px; width: 100%" />
        <div class="skeleton" style="height: 36px; width: 100%" />
      </div>

      <p v-else-if="store.materials.length === 0" class="empty-msg">
        No materials uploaded yet. Upload a supported file above to start building your knowledge library.
      </p>

      <div v-else class="table-wrap">
        <table class="materials-table">
          <thead>
            <tr>
              <th>Filename</th>
              <th>Type</th>
              <th>Size</th>
              <th>Uploaded</th>
              <th>Status</th>
              <th>Actions</th>
            </tr>
          </thead>
          <tbody>
            <tr v-for="item in store.materials" :key="item.source_id">
              <td class="cell-name">{{ item.original_filename }}</td>
              <td><span class="badge badge--accent">{{ item.media_type }}</span></td>
              <td>{{ formatBytes(item.file_size) }}</td>
              <td>{{ formatDate(item.created_at) }}</td>
              <td>
                <span
                  class="badge"
                  :class="
                    item.processing_status === 'processed'
                      ? 'badge--ok'
                      : item.processing_status === 'failed'
                        ? 'badge--err'
                        : 'badge--warn'
                  "
                >
                  {{ item.processing_status }}
                </span>
              </td>
              <td class="cell-actions">
                <button
                  type="button"
                  class="btn btn--secondary btn--sm"
                  @click="openDetails(item)"
                >
                  Details
                </button>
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

    <div
      v-if="selectedMaterial"
      class="modal-backdrop"
      role="dialog"
      aria-modal="true"
      aria-labelledby="material-detail-title"
      @click.self="selectedMaterial = null"
    >
      <div class="modal card">
        <div class="modal__head">
          <h2 id="material-detail-title">{{ selectedMaterial.original_filename }}</h2>
          <button type="button" class="btn btn--secondary btn--sm" @click="selectedMaterial = null">
            Close
          </button>
        </div>
        <div class="detail-grid">
          <div class="detail-row"><span>Source ID</span><code>{{ selectedMaterial.source_id }}</code></div>
          <div class="detail-row"><span>Media Type</span><strong>{{ selectedMaterial.media_type }}</strong></div>
          <div class="detail-row"><span>File Size</span><strong>{{ formatBytes(selectedMaterial.file_size) }}</strong></div>
          <div class="detail-row"><span>Processing Status</span><strong>{{ selectedMaterial.processing_status }}</strong></div>
          <div class="detail-row"><span>Uploaded</span><strong>{{ formatDate(selectedMaterial.created_at) }}</strong></div>
          <div v-if="selectedMaterial.segment_count !== undefined" class="detail-row">
            <span>Extracted Segments</span><strong>{{ selectedMaterial.segment_count }}</strong>
          </div>
        </div>
        <div v-if="selectedMaterial.warnings && selectedMaterial.warnings.length > 0" class="warnings-box">
          <strong>Ingestion Warnings</strong>
          <ul>
            <li v-for="w in selectedMaterial.warnings" :key="w">{{ w }}</li>
          </ul>
        </div>
      </div>
    </div>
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

.table-head {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: var(--space-3);
  margin-bottom: var(--space-4);
}

.table-head h2 {
  margin: 0;
  font-size: var(--text-lg);
}

.skeleton-list {
  display: flex;
  flex-direction: column;
  gap: var(--space-2);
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
  padding: var(--space-3);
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

.cell-actions {
  display: flex;
  gap: var(--space-2);
}

.modal-backdrop {
  position: fixed;
  inset: 0;
  background: rgba(17, 47, 42, 0.45);
  display: flex;
  align-items: center;
  justify-content: center;
  padding: var(--space-4);
  z-index: 70;
}

.modal {
  max-width: 520px;
  width: 100%;
}

.modal__head {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: var(--space-3);
  margin-bottom: var(--space-4);
}

.modal__head h2 {
  margin: 0;
  font-size: var(--text-lg);
  word-break: break-word;
}

.detail-grid {
  display: flex;
  flex-direction: column;
  gap: var(--space-2);
  font-size: var(--text-sm);
}

.detail-row {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: var(--space-3);
  padding: var(--space-2) 0;
  border-bottom: 1px solid var(--color-border);
}

.detail-row code {
  font-family: var(--font-mono);
  font-size: var(--text-xs);
}

.warnings-box {
  margin-top: var(--space-4);
  padding: var(--space-3);
  border-radius: var(--radius-sm);
  background: var(--color-warning-soft);
  font-size: var(--text-xs);
}

.warnings-box ul {
  margin: var(--space-2) 0 0;
  padding-left: 1.2rem;
}
</style>
