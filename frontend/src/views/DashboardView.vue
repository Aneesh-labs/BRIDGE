<script setup lang="ts">
import { computed, onMounted } from 'vue'
import { useAppStore } from '@/stores/app'

const store = useAppStore()

const greeting = computed(() => {
  const hour = new Date().getHours()
  const prefix = hour < 12 ? 'Good morning' : hour < 17 ? 'Good afternoon' : 'Good evening'
  return store.user?.display_name ? `${prefix}, ${store.user.display_name}.` : `${prefix}, Learner.`
})

const workflowSteps = computed(() => [
  {
    id: '01',
    subject: 'Layer 1 · Ingestion',
    title: 'Upload & Segment Material',
    description: 'Preserve PDF, DOCX, Markdown, or image notes and extract structured segments.',
    to: '/materials',
    progress: store.materials.length > 0 ? 100 : 0,
    statusLabel: store.materials.length > 0 ? `${store.materials.length} uploaded` : 'Ready to start',
  },
  {
    id: '02',
    subject: 'Layer 2 · ULR',
    title: 'Explore Concepts & Derivations',
    description: 'Inspect definitions, equations, prerequisites, and traceable source provenance.',
    to: '/explore',
    progress: store.totalSegments > 0 ? 50 : 0,
    statusLabel:
      store.totalSegments > 0
        ? `${store.totalSegments} segments`
        : 'Awaiting material',
  },
  {
    id: '03',
    subject: 'Layer 3 · Practice',
    title: 'Test Conceptual Mastery',
    description: 'Work through structured checks and inspect step-by-step explanations.',
    to: '/practice',
    progress: (store.learningHistory?.practice_attempts ?? 0) > 0 ? 100 : 0,
    statusLabel:
      store.learningHistory?.average_accuracy_pct != null
        ? `${store.learningHistory.average_accuracy_pct}% accuracy`
        : 'Not yet assessed',
  },
  {
    id: '04',
    subject: 'Layer 3 · Revision',
    title: 'Plan Spaced Recall',
    description: 'Revisit high-leverage concepts before forgetting curves set in.',
    to: '/revision',
    progress: store.revisionPlans.length > 0 ? 100 : 0,
    statusLabel:
      store.revisionPlans.length > 0
        ? `${store.revisionPlans.length} plan${store.revisionPlans.length === 1 ? '' : 's'}`
        : 'No active schedule',
  },
])

const quickActions = [
  { label: 'Upload material', to: '/materials', tag: 'Live API' },
  { label: 'Explain a concept', to: '/explore', tag: 'ULR' },
  { label: 'Define a term', to: '/library', tag: 'ULR' },
  { label: 'Generate a quiz', to: '/practice', tag: 'Preview' },
  { label: 'Revise a topic', to: '/revision', tag: 'Preview' },
]

function formatShortDate(iso: string): string {
  try {
    return new Intl.DateTimeFormat('en-US', { month: 'short', day: 'numeric' }).format(new Date(iso))
  } catch {
    return 'Recent'
  }
}

onMounted(() => {
  void store.checkBackendReadiness()
  if (store.isAuthenticated) {
    if (store.materials.length === 0) {
      void store.loadMaterials()
    }
    void store.loadLearningHistory()
    void store.loadRevisionPlans()
  }
})
</script>

<template>
  <div class="dashboard">
    <!-- Editorial Hero Banner (reference-inspired layout with BRIDGE Deep Forest + Amber palette) -->
    <section class="hero" aria-label="Learning workspace overview">
      <div class="hero__copy">
        <p class="hero__greeting">{{ greeting }}</p>
        <h1 class="hero__title">Your knowledge. Reconstructed for understanding.</h1>
        <p class="hero__subtitle">
          Transform your study materials into structured concepts, equations, and targeted practice.
        </p>
        <div class="hero__actions">
          <RouterLink to="/explore" class="btn btn--accent">
            <span>Explore Knowledge</span>
            <span aria-hidden="true">↗</span>
          </RouterLink>
          <RouterLink to="/materials" class="hero__ghost-link">
            Upload a source
          </RouterLink>
        </div>
      </div>

      <div class="hero__cards">
        <RouterLink to="/library" class="hero-card hero-card--light">
          <div class="hero-card__meta">
            <span class="hero-card__num">01</span>
            <span class="hero-card__arrow" aria-hidden="true">↗</span>
          </div>
          <h2 class="hero-card__title">Knowledge Library</h2>
          <p class="hero-card__desc">Structured ULR concepts, definitions &amp; provenance</p>
          <div class="hero-card__art" aria-hidden="true">
            <svg viewBox="0 0 180 78" fill="none" class="hero-svg">
              <rect x="10" y="10" width="160" height="58" rx="8" fill="#F7F7F2" stroke="#202923" stroke-width="1.6" />
              <circle cx="42" cy="39" r="11" fill="#E3F0ED" stroke="#236B5E" stroke-width="1.6" />
              <circle cx="92" cy="27" r="9" fill="#F6DFC2" stroke="#202923" stroke-width="1.6" />
              <circle cx="92" cy="52" r="9" fill="#FFFFFF" stroke="#202923" stroke-width="1.6" />
              <circle cx="142" cy="39" r="10" fill="#236B5E" stroke="#202923" stroke-width="1.6" />
              <path d="M53 36l30-8M53 42l30 8M101 29l31 8M101 50l31-8" stroke="#202923" stroke-width="1.4" />
            </svg>
          </div>
        </RouterLink>

        <RouterLink to="/practice" class="hero-card hero-card--amber">
          <div class="hero-card__meta">
            <span class="hero-card__num">02</span>
            <span class="hero-card__arrow" aria-hidden="true">↗</span>
          </div>
          <h2 class="hero-card__title">Practice &amp; Revision</h2>
          <p class="hero-card__desc">Conceptual checks &amp; spaced recall schedules</p>
          <div class="hero-card__art" aria-hidden="true">
            <svg viewBox="0 0 180 78" fill="none" class="hero-svg">
              <rect x="14" y="12" width="104" height="54" rx="7" fill="#FFFFFF" stroke="#202923" stroke-width="1.6" />
              <path d="M28 28h56M28 39h44M28 50h32" stroke="#202923" stroke-width="1.6" stroke-linecap="round" />
              <circle cx="144" cy="39" r="20" fill="#FFFFFF" stroke="#202923" stroke-width="1.6" />
              <path d="M135 39l6 6 12-12" stroke="#236B5E" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round" />
            </svg>
          </div>
        </RouterLink>
      </div>
    </section>

    <!-- Honest Learning Overview Metrics -->
    <section class="overview-grid" aria-label="Learning overview">
      <div class="metric card">
        <span class="metric__label">Learning Activity</span>
        <strong class="metric__value">
          {{ store.materials.length > 0 ? `${store.materials.length} source${store.materials.length === 1 ? '' : 's'}` : 'No activity yet' }}
        </strong>
        <span class="metric__hint">Materials processed this session</span>
      </div>

      <div class="metric card">
        <span class="metric__label">Extracted Segments</span>
        <strong class="metric__value">
          {{ store.totalSegments }}
        </strong>
        <span class="metric__hint">
          {{ store.totalSegments > 0 ? 'From uploaded ULR materials' : 'Upload a file to segment content' }}
        </span>
      </div>

      <div class="metric card">
        <span class="metric__label">Practice Accuracy</span>
        <strong class="metric__value">
          {{
            store.learningHistory?.average_accuracy_pct != null
              ? `${store.learningHistory.average_accuracy_pct}%`
              : 'Not assessed'
          }}
        </strong>
        <span class="metric__hint">
          {{
            (store.learningHistory?.practice_attempts ?? 0) > 0
              ? `${store.learningHistory?.practice_attempts} attempt(s) recorded`
              : 'Complete a practice check to record'
          }}
        </span>
      </div>

      <div class="metric card">
        <span class="metric__label">Revision Progress</span>
        <strong class="metric__value">
          {{
            store.revisionPlans.length > 0
              ? `${store.revisionPlans.length} plan${store.revisionPlans.length === 1 ? '' : 's'}`
              : '0 scheduled'
          }}
        </strong>
        <span class="metric__hint">
          {{ store.revisionPlans.length > 0 ? 'Active revision schedules' : 'Spaced recall queue is empty' }}
        </span>
      </div>
    </section>

    <!-- 2-Column Asymmetric Workspace -->
    <div class="workspace-grid">
      <div class="workspace-grid__main">
        <!-- Continue Learning / Module Pathway -->
        <section class="card pathway">
          <div class="section-head">
            <div>
              <p class="section-eyebrow">Adaptive Learning Pathway</p>
              <h2 class="section-title">BRIDGE Knowledge Reconstruction</h2>
            </div>
            <RouterLink to="/materials" class="btn btn--secondary btn--sm">
              Upload Source
            </RouterLink>
          </div>

          <div class="pathway-list">
            <RouterLink
              v-for="step in workflowSteps"
              :key="step.id"
              :to="step.to"
              class="pathway-row"
            >
              <div class="pathway-row__badge">{{ step.id }}</div>
              <div class="pathway-row__body">
                <div class="pathway-row__top">
                  <span class="pathway-row__subject">{{ step.subject }}</span>
                  <span class="pathway-row__status">{{ step.statusLabel }}</span>
                </div>
                <h3 class="pathway-row__title">{{ step.title }}</h3>
                <p class="pathway-row__desc">{{ step.description }}</p>
              </div>
              <div class="pathway-row__progress" aria-label="Step progress">
                <div class="progress-track">
                  <div class="progress-fill" :style="{ width: `${step.progress}%` }" />
                </div>
                <span class="progress-text">{{ step.progress }}%</span>
              </div>
            </RouterLink>
          </div>
        </section>

        <!-- Quick Actions -->
        <section class="card quick-actions" aria-label="Quick actions">
          <div class="section-head">
            <div>
              <p class="section-eyebrow">Quick Actions</p>
              <h2 class="section-title">Start an educational operation</h2>
            </div>
          </div>
          <div class="actions-row">
            <RouterLink
              v-for="action in quickActions"
              :key="action.label"
              :to="action.to"
              class="action-pill"
            >
              <span>{{ action.label }}</span>
              <span class="badge">{{ action.tag }}</span>
            </RouterLink>
          </div>
        </section>
      </div>

      <!-- Right Column: My Materials & Backend Status -->
      <aside class="workspace-grid__side">
        <section class="card materials-panel">
          <div class="section-head">
            <div>
              <p class="section-eyebrow">Layer 1 · Sources</p>
              <h2 class="section-title">My Materials</h2>
            </div>
            <RouterLink to="/materials" class="section-link">Manage</RouterLink>
          </div>

          <div v-if="store.materials.length === 0" class="empty-box">
            <p class="empty-box__title">No materials uploaded yet</p>
            <p class="empty-box__desc">
              Upload a PDF, DOCX, TXT, Markdown, or image file to generate ULR concepts.
            </p>
            <RouterLink to="/materials" class="btn btn--primary btn--sm">
              Upload First Material
            </RouterLink>
          </div>

          <ul v-else class="material-list">
            <li v-for="item in store.materials.slice(0, 5)" :key="item.source_id" class="material-item">
              <div class="material-item__top">
                <span class="badge badge--accent">{{ item.media_type }}</span>
                <span class="material-item__date">{{ formatShortDate(item.created_at) }}</span>
              </div>
              <p class="material-item__name">{{ item.original_filename }}</p>
              <div class="material-item__meta">
                <span>Status: {{ item.processing_status }}</span>
                <span v-if="(item.segment_count ?? item.ulr_summary?.segment_count) !== undefined">
                  {{ item.segment_count ?? item.ulr_summary?.segment_count }} segments
                </span>
              </div>
            </li>
          </ul>
        </section>

        <section class="card connectivity-panel">
          <div class="section-head">
            <div>
              <p class="section-eyebrow">System Health</p>
              <h2 class="section-title">Backend &amp; Database</h2>
            </div>
          </div>

          <div v-if="store.loadingHealth" class="skeleton-stack">
            <div class="skeleton" style="height: 18px; width: 70%" />
            <div class="skeleton" style="height: 18px; width: 55%" />
          </div>

          <div v-else class="health-rows">
            <div class="health-row">
              <span>API Liveness</span>
              <span class="badge" :class="store.health ? 'badge--ok' : 'badge--err'">
                {{ store.health ? store.health.status.toUpperCase() : 'UNREACHABLE' }}
              </span>
            </div>
            <div class="health-row">
              <span>Database</span>
              <span
                class="badge"
                :class="store.readiness?.database === 'connected' ? 'badge--ok' : 'badge--warn'"
              >
                {{ store.readiness?.database || 'Checking' }}
              </span>
            </div>
            <p v-if="store.healthError" class="health-note health-note--err">
              {{ store.healthError }}
            </p>
            <p v-else-if="store.readiness && store.readiness.database !== 'connected'" class="health-note">
              {{ store.readiness.detail }}
            </p>
          </div>
        </section>
      </aside>
    </div>
  </div>
</template>

<style scoped>
.dashboard {
  display: flex;
  flex-direction: column;
  gap: var(--space-6);
}

/* Editorial Hero Banner */
.hero {
  background: var(--color-forest);
  color: #ffffff;
  border-radius: var(--radius-lg);
  padding: var(--space-8);
  display: grid;
  grid-template-columns: minmax(0, 1.15fr) minmax(0, 1fr);
  gap: var(--space-6);
  align-items: center;
}

.hero__greeting {
  margin: 0 0 var(--space-2);
  font-size: var(--text-sm);
  font-weight: 500;
  color: var(--color-accent-soft);
}

.hero__title {
  margin: 0 0 var(--space-3);
  font-size: var(--text-3xl);
  line-height: 1.15;
  letter-spacing: -0.02em;
  font-weight: 700;
}

.hero__subtitle {
  margin: 0 0 var(--space-5);
  font-size: var(--text-sm);
  color: #cddbd5;
  max-width: 46ch;
}

.hero__actions {
  display: flex;
  align-items: center;
  flex-wrap: wrap;
  gap: var(--space-4);
}

.hero__ghost-link {
  color: #ffffff;
  font-size: var(--text-sm);
  font-weight: 600;
  border-bottom: 1px solid rgba(255, 255, 255, 0.35);
  padding-bottom: 2px;
}

.hero__cards {
  display: grid;
  grid-template-columns: repeat(2, minmax(0, 1fr));
  gap: var(--space-4);
}

.hero-card {
  border-radius: var(--radius-md);
  padding: var(--space-4);
  display: flex;
  flex-direction: column;
  gap: var(--space-2);
  color: var(--color-text);
  transition: transform var(--duration-fast) var(--ease-standard);
}

.hero-card:hover {
  transform: translateY(-2px);
}

.hero-card--light {
  background: #ffffff;
}

.hero-card--amber {
  background: var(--color-accent-soft);
}

.hero-card__meta {
  display: flex;
  justify-content: space-between;
  align-items: center;
  font-size: var(--text-xs);
  font-weight: 700;
  color: var(--color-text-muted);
}

.hero-card__title {
  margin: 0;
  font-size: var(--text-base);
  font-weight: 700;
  color: var(--color-forest-deep);
}

.hero-card__desc {
  margin: 0;
  font-size: var(--text-xs);
  color: var(--color-text-muted);
  line-height: 1.4;
}

.hero-card__art {
  margin-top: auto;
  padding-top: var(--space-2);
}

.hero-svg {
  width: 100%;
  height: auto;
  display: block;
}

/* Overview Metrics */
.overview-grid {
  display: grid;
  grid-template-columns: repeat(4, minmax(0, 1fr));
  gap: var(--space-4);
}

.metric {
  padding: var(--space-4) var(--space-5);
  display: flex;
  flex-direction: column;
  gap: 0.25rem;
}

.metric__label {
  font-size: var(--text-xs);
  font-weight: 600;
  color: var(--color-text-subtle);
  text-transform: uppercase;
  letter-spacing: 0.04em;
}

.metric__value {
  font-size: var(--text-xl);
  font-weight: 700;
  color: var(--color-text);
  font-variant-numeric: tabular-nums;
}

.metric__hint {
  font-size: var(--text-xs);
  color: var(--color-text-muted);
}

/* 2-Column Asymmetric Workspace */
.workspace-grid {
  display: grid;
  grid-template-columns: minmax(0, 1.55fr) minmax(290px, 1fr);
  gap: var(--space-6);
  align-items: start;
}

.workspace-grid__main,
.workspace-grid__side {
  display: flex;
  flex-direction: column;
  gap: var(--space-6);
}

.section-head {
  display: flex;
  align-items: flex-start;
  justify-content: space-between;
  gap: var(--space-3);
  margin-bottom: var(--space-4);
}

.section-eyebrow {
  margin: 0 0 0.15rem;
  font-size: var(--text-xs);
  font-weight: 600;
  color: var(--color-primary);
  text-transform: uppercase;
  letter-spacing: 0.05em;
}

.section-title {
  margin: 0;
  font-size: var(--text-lg);
  font-weight: 700;
}

.section-link {
  font-size: var(--text-xs);
  font-weight: 600;
}

/* Pathway List */
.pathway-list {
  display: flex;
  flex-direction: column;
  gap: var(--space-3);
}

.pathway-row {
  display: grid;
  grid-template-columns: 40px minmax(0, 1fr) 120px;
  gap: var(--space-4);
  align-items: center;
  padding: var(--space-3) var(--space-4);
  border-radius: var(--radius-md);
  border: 1px solid var(--color-border);
  background: var(--color-surface-subtle);
  color: var(--color-text);
  transition:
    border-color var(--duration-fast) var(--ease-standard),
    background-color var(--duration-fast) var(--ease-standard);
}

.pathway-row:hover {
  border-color: var(--color-primary);
  background: var(--color-surface);
}

.pathway-row__badge {
  width: 40px;
  height: 40px;
  border-radius: 50%;
  background: var(--color-primary-soft);
  color: var(--color-primary);
  font-size: var(--text-xs);
  font-weight: 700;
  display: inline-flex;
  align-items: center;
  justify-content: center;
}

.pathway-row__top {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: var(--space-2);
  margin-bottom: 0.15rem;
}

.pathway-row__subject {
  font-size: var(--text-xs);
  font-weight: 600;
  color: var(--color-primary);
}

.pathway-row__status {
  font-size: var(--text-xs);
  color: var(--color-text-subtle);
}

.pathway-row__title {
  margin: 0 0 0.2rem;
  font-size: var(--text-sm);
  font-weight: 700;
}

.pathway-row__desc {
  margin: 0;
  font-size: var(--text-xs);
  color: var(--color-text-muted);
}

.pathway-row__progress {
  display: flex;
  align-items: center;
  gap: var(--space-2);
}

.progress-track {
  flex: 1;
  height: 6px;
  border-radius: var(--radius-pill);
  background: var(--color-border);
  overflow: hidden;
}

.progress-fill {
  height: 100%;
  background: var(--color-primary);
  border-radius: var(--radius-pill);
}

.progress-text {
  font-size: var(--text-xs);
  font-weight: 600;
  color: var(--color-text-muted);
  font-variant-numeric: tabular-nums;
}

/* Quick Actions */
.actions-row {
  display: flex;
  flex-wrap: wrap;
  gap: var(--space-2);
}

.action-pill {
  display: inline-flex;
  align-items: center;
  gap: var(--space-2);
  padding: 0.5rem 0.85rem;
  border-radius: var(--radius-pill);
  border: 1px solid var(--color-border);
  background: var(--color-surface-subtle);
  color: var(--color-text);
  font-size: var(--text-sm);
  font-weight: 500;
}

.action-pill:hover {
  border-color: var(--color-primary);
  background: var(--color-primary-soft);
}

/* Right Side Panels */
.empty-box {
  padding: var(--space-5);
  border-radius: var(--radius-md);
  border: 1px dashed var(--color-border-strong);
  background: var(--color-surface-subtle);
  text-align: center;
}

.empty-box__title {
  margin: 0 0 var(--space-1);
  font-size: var(--text-sm);
  font-weight: 600;
}

.empty-box__desc {
  margin: 0 0 var(--space-4);
  font-size: var(--text-xs);
  color: var(--color-text-muted);
}

.material-list {
  list-style: none;
  margin: 0;
  padding: 0;
  display: flex;
  flex-direction: column;
  gap: var(--space-3);
}

.material-item {
  padding: var(--space-3);
  border-radius: var(--radius-sm);
  border: 1px solid var(--color-border);
  background: var(--color-surface-subtle);
}

.material-item__top,
.material-item__meta {
  display: flex;
  align-items: center;
  justify-content: space-between;
  font-size: var(--text-xs);
  color: var(--color-text-muted);
}

.material-item__name {
  margin: var(--space-2) 0 var(--space-1);
  font-size: var(--text-sm);
  font-weight: 600;
  word-break: break-word;
}

.skeleton-stack {
  display: flex;
  flex-direction: column;
  gap: var(--space-2);
}

.health-rows {
  display: flex;
  flex-direction: column;
  gap: var(--space-3);
}

.health-row {
  display: flex;
  align-items: center;
  justify-content: space-between;
  font-size: var(--text-sm);
}

.health-note {
  margin: 0;
  font-size: var(--text-xs);
  color: var(--color-text-muted);
}

.health-note--err {
  color: var(--color-error);
}

@media (max-width: 1120px) {
  .hero {
    grid-template-columns: 1fr;
  }

  .overview-grid {
    grid-template-columns: repeat(2, minmax(0, 1fr));
  }

  .workspace-grid {
    grid-template-columns: 1fr;
  }
}

@media (max-width: 640px) {
  .hero {
    padding: var(--space-5);
  }

  .hero__title {
    font-size: var(--text-2xl);
  }

  .hero__cards {
    grid-template-columns: 1fr;
  }

  .overview-grid {
    grid-template-columns: 1fr;
  }

  .pathway-row {
    grid-template-columns: 36px minmax(0, 1fr);
  }

  .pathway-row__progress {
    grid-column: 1 / -1;
  }
}
</style>
