<script setup lang="ts">
import { computed, onMounted, onUnmounted, ref } from 'vue'
import KatexFormula from '@/components/KatexFormula.vue'
import {
  cancelAnalysisJob,
  getAnalysisJob,
  listAnalysisJobs,
  retryAnalysisJob,
  startAnalysisJob,
  type AnalysisJobItem,
  type LearningArtifactPayload,
} from '@/services/api'
import { useAppStore, type MaterialItem } from '@/stores/app'

const MAX_UPLOAD_BYTES = 25 * 1024 * 1024
const ALLOWED_EXTENSIONS = ['.pdf', '.docx', '.txt', '.md', '.png', '.jpg', '.jpeg']

const store = useAppStore()
const isDragging = ref(false)
const fileInput = ref<HTMLInputElement | null>(null)
const validationError = ref<string | null>(null)
const selectedMaterial = ref<MaterialItem | null>(null)

const statusFilter = ref<'all' | 'completed' | 'processing' | 'failed'>('all')
const filterText = ref('')
const analyzingId = ref<string | null>(null)
const notesResult = ref<LearningArtifactPayload | null>(null)
const notesError = ref<string | null>(null)
const activeJobsBySource = ref<Record<string, AnalysisJobItem>>({})
const pollTimers = new Map<string, number>()

const TERMINAL_JOB_STATUSES = new Set(['COMPLETED', 'PARTIAL', 'FAILED', 'CANCELLED', 'DISPATCH_FAILED'])

function clearPollTimer(jobId: string): void {
  const timer = pollTimers.get(jobId)
  if (timer !== undefined) {
    window.clearTimeout(timer)
    pollTimers.delete(jobId)
  }
}

function scheduleJobPoll(jobId: string, sourceId: string, filename: string, attempt = 0): void {
  if (pollTimers.has(jobId) || !store.token) return
  const delayMs = Math.min(8000, 2000 + attempt * 1500)
  const timer = window.setTimeout(async () => {
    pollTimers.delete(jobId)
    if (!store.token) return
    try {
      const updated = await getAnalysisJob(store.token, jobId)
      activeJobsBySource.value = { ...activeJobsBySource.value, [sourceId]: updated }

      if (TERMINAL_JOB_STATUSES.has(updated.status)) {
        if (analyzingId.value === sourceId) {
          analyzingId.value = null
        }
        if (updated.status === 'COMPLETED' || updated.status === 'PARTIAL') {
          await Promise.all([store.loadMaterials(), store.loadULRKnowledge()])
          const qCount = Number(updated.result_artifacts?.question_count ?? 0)
          store.pushToast(
            updated.status === 'COMPLETED'
              ? `Analysed "${filename}": ${qCount} questions uploaded to Practice.`
              : `Partially analysed "${filename}": ${qCount} questions uploaded to Practice.`,
            'success',
          )
        } else if (updated.status === 'FAILED' || updated.status === 'DISPATCH_FAILED') {
          notesError.value =
            updated.safe_error_message ||
            (updated.status === 'DISPATCH_FAILED'
              ? 'Workflow dispatch failed. Check Render Workflows configuration or retry.'
              : 'Background analysis failed.')
          store.pushToast(notesError.value, 'error')
        } else {
          store.pushToast(`Analysis cancelled for "${filename}".`, 'info')
        }
        return
      }
      scheduleJobPoll(jobId, sourceId, filename, attempt + 1)
    } catch {
      if (attempt < 5) {
        scheduleJobPoll(jobId, sourceId, filename, attempt + 1)
      } else {
        if (analyzingId.value === sourceId) {
          analyzingId.value = null
        }
        notesError.value = 'Polling connection interrupted. Refresh to check job progress.'
        store.pushToast(notesError.value, 'error')
      }
    }
  }, delayMs)
  pollTimers.set(jobId, timer)
}

const filteredMaterials = computed(() => {
  const q = filterText.value.trim().toLowerCase()
  return store.materials.filter((item) => {
    const statusOk = statusFilter.value === 'all' || item.processing_status === statusFilter.value
    const textOk =
      !q ||
      item.original_filename.toLowerCase().includes(q) ||
      item.media_type.toLowerCase().includes(q)
    return statusOk && textOk
  })
})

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

async function handleAnalyzeNotes(item: MaterialItem): Promise<void> {
  if (!store.token) return
  const existing = activeJobsBySource.value[item.source_id]
  if (analyzingId.value === item.source_id || (existing && !TERMINAL_JOB_STATUSES.has(existing.status))) {
    store.pushToast(`Analysis is already running for "${item.original_filename}".`, 'info')
    return
  }
  analyzingId.value = item.source_id
  notesError.value = null
  try {
    const job = await startAnalysisJob(store.token, item.source_id, false)
    activeJobsBySource.value = { ...activeJobsBySource.value, [item.source_id]: job }
    store.pushToast(`Analysis queued for "${item.original_filename}". Processing in background...`, 'info')
    if (TERMINAL_JOB_STATUSES.has(job.status)) {
      analyzingId.value = null
      if (job.status === 'COMPLETED' || job.status === 'PARTIAL') {
        await Promise.all([store.loadMaterials(), store.loadULRKnowledge()])
      } else if (job.status === 'DISPATCH_FAILED' || job.status === 'FAILED') {
        notesError.value = job.safe_error_message || 'Workflow dispatch failed.'
        store.pushToast(notesError.value, 'error')
      }
    } else {
      scheduleJobPoll(job.job_id, item.source_id, item.original_filename, 0)
    }
  } catch (err) {
    analyzingId.value = null
    notesError.value = err instanceof Error ? err.message : 'Unable to start analysis job.'
    store.pushToast(notesError.value, 'error')
  }
}

async function handleRetryJob(item: MaterialItem, jobId: string): Promise<void> {
  if (!store.token) return
  try {
    const job = await retryAnalysisJob(store.token, jobId)
    activeJobsBySource.value = { ...activeJobsBySource.value, [item.source_id]: job }
    scheduleJobPoll(job.job_id, item.source_id, item.original_filename, 0)
    store.pushToast(`Retrying analysis for "${item.original_filename}".`, 'info')
  } catch (err) {
    notesError.value = err instanceof Error ? err.message : 'Unable to retry analysis job.'
    store.pushToast(notesError.value, 'error')
  }
}

async function handleCancelJob(item: MaterialItem, jobId: string): Promise<void> {
  if (!store.token) return
  clearPollTimer(jobId)
  try {
    const job = await cancelAnalysisJob(store.token, jobId)
    activeJobsBySource.value = { ...activeJobsBySource.value, [item.source_id]: job }
    if (analyzingId.value === item.source_id) analyzingId.value = null
    store.pushToast(`Cancelled analysis for "${item.original_filename}".`, 'info')
  } catch (err) {
    notesError.value = err instanceof Error ? err.message : 'Unable to cancel analysis job.'
    store.pushToast(notesError.value, 'error')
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

onMounted(async () => {
  if (store.isAuthenticated && store.token) {
    await store.loadMaterials()
    if (store.materials.length > 0) {
      try {
        const jobs = await listAnalysisJobs(store.token)
        for (const job of jobs) {
          if (!activeJobsBySource.value[job.source_id]) {
            activeJobsBySource.value = { ...activeJobsBySource.value, [job.source_id]: job }
            if (!TERMINAL_JOB_STATUSES.has(job.status)) {
              const mat = store.materials.find((m) => m.source_id === job.source_id)
              scheduleJobPoll(job.job_id, job.source_id, mat?.original_filename || 'material', 0)
            }
          }
        }
      } catch {
        // Non-fatal: materials list still renders
      }
    }
  }
})

onUnmounted(() => {
  for (const jobId of Array.from(pollTimers.keys())) {
    clearPollTimer(jobId)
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
          Upload study documents to preserve originals, build ULR representations, and run AI notes analysis.
        </p>
      </div>
      <div class="formats-row" aria-label="Supported formats">
        <span class="badge badge--teal">PDF</span>
        <span class="badge badge--teal">DOCX</span>
        <span class="badge badge--teal">TXT</span>
        <span class="badge badge--teal">MD</span>
        <span class="badge badge--teal">PNG / JPEG</span>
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
        accept=".pdf,.docx,.txt,.md,.png,.jpg,.jpeg,.webp"
        aria-label="Choose a study material file to upload"
        @change="handleFiles(($event.target as HTMLInputElement).files)"
      />
      <div class="dropzone__icon" aria-hidden="true">
        <svg width="34" height="34" viewBox="0 0 24 24" fill="none">
          <path d="M12 16V4M7 9l5-5 5 5" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" />
          <path d="M4 16v3a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2v-3" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" />
        </svg>
      </div>
      <h2>Drop your study material here</h2>
      <p class="dropzone__sub">
        Supports PDF, DOCX, TXT, Markdown, PNG, JPEG, and WEBP up to 20 MB. Files are validated, hashed, and persisted.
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
        <h2>Uploaded Materials ({{ filteredMaterials.length }})</h2>
        <div class="filter-bar">
          <input
            v-model="filterText"
            type="search"
            class="filter-input"
            placeholder="Filter by filename..."
            aria-label="Filter uploaded materials"
          />
          <select v-model="statusFilter" class="filter-select" aria-label="Filter by status">
            <option value="all">All statuses</option>
            <option value="completed">Completed</option>
            <option value="processing">Processing</option>
            <option value="failed">Failed</option>
          </select>
          <button
            type="button"
            class="btn btn--secondary btn--sm"
            :disabled="store.loadingMaterials"
            @click="store.loadMaterials()"
          >
            {{ store.loadingMaterials ? 'Refreshing...' : 'Refresh' }}
          </button>
        </div>
      </div>

      <p v-if="store.materialsError" class="dropzone__err" role="alert">{{ store.materialsError }}</p>

      <div v-if="store.loadingMaterials && store.materials.length === 0" class="skeleton-list">
        <div class="skeleton" style="height: 44px; width: 100%" />
        <div class="skeleton" style="height: 44px; width: 100%" />
      </div>

      <p v-else-if="filteredMaterials.length === 0" class="empty-msg">
        No matching materials found. Upload a supported file above to start.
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
            <tr v-for="item in filteredMaterials" :key="item.source_id">
              <td class="cell-name">{{ item.original_filename }}</td>
              <td><span class="badge badge--teal">{{ item.media_type }}</span></td>
              <td>{{ formatBytes(item.file_size) }}</td>
              <td>{{ formatDate(item.created_at) }}</td>
              <td>
                <span
                  class="badge"
                  :class="item.analyzed ? 'badge--ok' : 'badge--warn'"
                  :title="item.shortfall_reason || undefined"
                >
                  {{
                    item.analyzed
                      ? `Analyzed · v${item.bank_version || 1} · ${item.question_bank_count ?? 0} MCQs`
                      : 'Not Analyzed'
                  }}
                </span>
              </td>
              <td class="cell-actions">
                <button
                  type="button"
                  class="btn btn--primary btn--sm"
                  :disabled="analyzingId === item.source_id || (activeJobsBySource[item.source_id] && !TERMINAL_JOB_STATUSES.has(activeJobsBySource[item.source_id].status))"
                  @click="handleAnalyzeNotes(item)"
                >
                  {{
                    activeJobsBySource[item.source_id] && !TERMINAL_JOB_STATUSES.has(activeJobsBySource[item.source_id].status)
                      ? `${activeJobsBySource[item.source_id].status} (${activeJobsBySource[item.source_id].current_stage || 'queued'})`
                      : analyzingId === item.source_id
                        ? 'Starting...'
                        : 'Analyze Notes'
                  }}
                </button>
                <button
                  v-if="activeJobsBySource[item.source_id] && !TERMINAL_JOB_STATUSES.has(activeJobsBySource[item.source_id].status)"
                  type="button"
                  class="btn btn--secondary btn--sm"
                  @click="handleCancelJob(item, activeJobsBySource[item.source_id].job_id)"
                >
                  Cancel
                </button>
                <button
                  v-else-if="activeJobsBySource[item.source_id]?.status === 'FAILED' || activeJobsBySource[item.source_id]?.status === 'PARTIAL' || activeJobsBySource[item.source_id]?.status === 'DISPATCH_FAILED'"
                  type="button"
                  class="btn btn--secondary btn--sm"
                  @click="handleRetryJob(item, activeJobsBySource[item.source_id].job_id)"
                >
                  Retry
                </button>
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
                  @click="store.removeMaterial(item.source_id)"
                >
                  Delete
                </button>
              </td>
            </tr>
          </tbody>
        </table>
      </div>
    </section>

    <!-- Notes Analysis Modal -->
    <div
      v-if="notesResult"
      class="modal-backdrop"
      role="dialog"
      aria-modal="true"
      aria-labelledby="notes-modal-title"
      @click.self="notesResult = null"
    >
      <div class="modal modal--wide card">
        <div class="modal__head">
          <div>
            <span class="badge badge--violet">AI Notes Analysis Complete</span>
            <h2 id="notes-modal-title">
              {{ String(((notesResult.content.summary as Record<string, unknown> | undefined)?.title) || notesResult.content.filename || 'Material Summary') }}
            </h2>
          </div>
          <button type="button" class="btn btn--secondary btn--sm" @click="notesResult = null">Close</button>
        </div>

        <div class="analysis-stats">
          <span class="badge badge--ok">{{ Number(notesResult.content.question_count || 0) }} MCQs uploaded to Practice</span>
          <span class="badge badge--teal">{{ ((notesResult.content.knowledge as Record<string, unknown> | undefined)?.formulas as unknown[] | undefined)?.length || 0 }} Formulas</span>
          <span class="badge badge--violet">{{ ((notesResult.content.knowledge as Record<string, unknown> | undefined)?.concepts as unknown[] | undefined)?.length || 0 }} Concepts</span>
        </div>

        <p class="notes-idea">
          <strong>Central Idea:</strong>
          {{ String(((notesResult.content.summary as Record<string, unknown> | undefined)?.central_idea) || notesResult.content.central_idea || '') }}
        </p>

        <div v-if="(((notesResult.content.summary as Record<string, unknown> | undefined)?.key_takeaways) as string[] | undefined)?.length" class="notes-block">
          <h3>Key Takeaways</h3>
          <ul>
            <li v-for="(pt, idx) in (((notesResult.content.summary as Record<string, unknown>).key_takeaways) as string[])" :key="idx">{{ pt }}</li>
          </ul>
        </div>

        <div v-if="(((notesResult.content.knowledge as Record<string, unknown> | undefined)?.formulas) as Array<{ name?: string; latex?: string }> | undefined)?.length" class="notes-block">
          <h3>Extracted Formulas</h3>
          <div v-for="(eq, idx) in (((notesResult.content.knowledge as Record<string, unknown>).formulas) as Array<{ name?: string; latex?: string }>)" :key="idx">
            <KatexFormula :expression="eq.latex || ''" display-mode />
          </div>
        </div>
      </div>
    </div>

    <!-- Material Details Modal -->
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
          <div class="detail-row"><span>Status</span><strong>{{ selectedMaterial.processing_status }}</strong></div>
          <div class="detail-row"><span>Uploaded</span><strong>{{ formatDate(selectedMaterial.created_at) }}</strong></div>
          <div v-if="(selectedMaterial.segment_count ?? selectedMaterial.ulr_summary?.segment_count) !== undefined" class="detail-row">
            <span>Segments</span><strong>{{ selectedMaterial.segment_count ?? selectedMaterial.ulr_summary?.segment_count }}</strong>
          </div>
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
  padding: var(--space-8) var(--space-6);
  border: 2px dashed var(--color-border-strong);
  background: var(--color-surface);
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
  flex-wrap: wrap;
  gap: var(--space-3);
  margin-bottom: var(--space-4);
}

.table-head h2 {
  margin: 0;
  font-size: var(--text-lg);
}

.filter-bar {
  display: flex;
  flex-wrap: wrap;
  gap: var(--space-2);
}

.filter-input,
.filter-select {
  min-height: 36px;
  padding: 0.35rem 0.75rem;
  border-radius: var(--radius-sm);
  border: 1px solid var(--color-border-strong);
  background: var(--color-surface);
  font-size: var(--text-xs);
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
  flex-wrap: wrap;
  gap: var(--space-2);
}

.modal-backdrop {
  position: fixed;
  inset: 0;
  background: rgba(14, 43, 38, 0.55);
  display: flex;
  align-items: center;
  justify-content: center;
  padding: var(--space-4);
  z-index: 70;
}

.modal {
  max-width: 520px;
  width: 100%;
  max-height: 85vh;
  overflow-y: auto;
}

.modal--wide {
  max-width: 680px;
}

.modal__head {
  display: flex;
  align-items: flex-start;
  justify-content: space-between;
  gap: var(--space-3);
  margin-bottom: var(--space-4);
}

.modal__head h2 {
  margin: var(--space-1) 0 0;
  font-size: var(--text-lg);
  word-break: break-word;
}

.notes-idea {
  margin: 0 0 var(--space-4);
  font-size: var(--text-sm);
}

.notes-block h3 {
  margin: var(--space-4) 0 var(--space-2);
  font-size: var(--text-sm);
}

.notes-block ul {
  margin: 0;
  padding-left: 1.2rem;
  font-size: var(--text-sm);
  color: var(--color-text-muted);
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
</style>
