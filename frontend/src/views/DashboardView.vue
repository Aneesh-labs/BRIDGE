<script setup lang="ts">
import { computed, onMounted } from 'vue'
import { useAppStore } from '@/stores/app'

const store = useAppStore()

const greeting = computed(() =>
  store.user?.display_name ? `Welcome back, ${store.user.display_name}.` : 'Welcome back.',
)

const workflowSteps = computed(() => [
  {
    id: '01',
    subject: 'Layer 1 · Ingestion',
    title: 'Upload & Segment Material',
    description: 'Preserve PDF, DOCX, Markdown, or image notes and extract structured segments.',
    to: '/materials',
    accent: 'teal',
    progress: store.materials.length > 0 ? 100 : 0,
    statusLabel: store.materials.length > 0 ? `${store.materials.length} uploaded` : 'Ready to start',
  },
  {
    id: '02',
    subject: 'Layer 2 · ULR',
    title: 'Explore Concepts & Derivations',
    description: 'Inspect definitions, equations, prerequisites, and traceable source provenance.',
    to: '/explore',
    accent: 'violet',
    progress: store.totalSegments > 0 ? 50 : 0,
    statusLabel: store.totalSegments > 0 ? `${store.totalSegments} segments` : 'Awaiting material',
  },
  {
    id: '03',
    subject: 'Layer 3 · Practice',
    title: 'Test Conceptual Mastery',
    description: 'Work through grounded checks and inspect step-by-step explanations.',
    to: '/practice',
    accent: 'amber',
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
    description: 'Distribute high-leverage concepts before your exam date.',
    to: '/revision',
    accent: 'cyan',
    progress: store.revisionPlans.length > 0 ? 100 : 0,
    statusLabel:
      store.revisionPlans.length > 0
        ? `${store.revisionPlans.length} plan${store.revisionPlans.length === 1 ? '' : 's'}`
        : 'No active schedule',
  },
])

const quickActions = [
  { label: 'Upload material', to: '/materials', tag: 'Layer 1', badgeClass: 'badge--teal' },
  { label: 'Analyze notes', to: '/materials', tag: 'AI', badgeClass: 'badge--violet' },
  { label: 'Explore concepts', to: '/explore', tag: 'Interactive', badgeClass: 'badge--violet' },
  { label: 'Generate quiz', to: '/practice', tag: 'Practice', badgeClass: 'badge--accent' },
  { label: 'Schedule revision', to: '/revision', tag: 'Plan', badgeClass: 'badge--cyan' },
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
    <section class="hero" aria-label="Learning workspace overview">
      <div class="hero__copy">
        <p class="hero__greeting">{{ greeting }} What would you like to understand today?</p>
        <h1 class="hero__title">Your knowledge. Reconstructed for understanding.</h1>
        <p class="hero__subtitle">
          Upload study materials, inspect structured ULR concepts, explore interactive models, and test mastery.
        </p>
        <div class="hero__actions">
          <RouterLink to="/explore" class="btn btn--accent">
            <span>Explore Concepts</span>
            <span aria-hidden="true">↗</span>
          </RouterLink>
          <RouterLink to="/materials" class="hero__ghost-link">
            Upload a source
          </RouterLink>
        </div>
      </div>

      <div class="hero__cards">
        <RouterLink to="/library" class="hero-card hero-card--teal">
          <div class="hero-card__meta">
            <span class="hero-card__num">01</span>
            <span class="hero-card__arrow" aria-hidden="true">↗</span>
          </div>
          <h2 class="hero-card__title">Knowledge Library</h2>
          <p class="hero-card__desc">Structured ULR concepts, definitions &amp; equations</p>
          <div class="hero-card__art" aria-hidden="true">
            <svg viewBox="0 0 180 74" fill="none" class="hero-svg">
              <rect x="8" y="8" width="164" height="58" rx="8" fill="#F6F7F3" stroke="#143B34" stroke-width="1.5" />
              <circle cx="42" cy="37" r="10" fill="#E2F1EE" stroke="#1E6B5E" stroke-width="1.6" />
              <circle cx="92" cy="25" r="8" fill="#F9E6CF" stroke="#143B34" stroke-width="1.6" />
              <circle cx="92" cy="49" r="8" fill="#FFFFFF" stroke="#143B34" stroke-width="1.6" />
              <circle cx="140" cy="37" r="10" fill="#1E6B5E" stroke="#143B34" stroke-width="1.6" />
              <path d="M52 34l32-8M52 40l32 8M100 27l30 8M100 47l30-8" stroke="#143B34" stroke-width="1.4" />
            </svg>
          </div>
        </RouterLink>

        <RouterLink to="/practice" class="hero-card hero-card--amber">
          <div class="hero-card__meta">
            <span class="hero-card__num">02</span>
            <span class="hero-card__arrow" aria-hidden="true">↗</span>
          </div>
          <h2 class="hero-card__title">Practice &amp; Recall</h2>
          <p class="hero-card__desc">Grounded conceptual checks &amp; spaced revision</p>
          <div class="hero-card__art" aria-hidden="true">
            <svg viewBox="0 0 180 74" fill="none" class="hero-svg">
              <rect x="12" y="10" width="104" height="54" rx="7" fill="#FFFFFF" stroke="#143B34" stroke-width="1.5" />
              <path d="M26 26h56M26 37h44M26 48h32" stroke="#143B34" stroke-width="1.6" stroke-linecap="round" />
              <circle cx="144" cy="37" r="19" fill="#FFFFFF" stroke="#143B34" stroke-width="1.5" />
              <path d="M135 37l6 6 12-12" stroke="#1E6B5E" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round" />
            </svg>
          </div>
        </RouterLink>
      </div>
    </section>

    <section class="overview-grid" aria-label="Learning overview">
      <div class="metric card card--interactive">
        <span class="metric__label">Materials</span>
        <strong class="metric__value">
          {{ store.materials.length > 0 ? `${store.materials.length} source${store.materials.length === 1 ? '' : 's'}` : 'No activity yet' }}
        </strong>
        <span class="metric__hint">Persisted in your account</span>
      </div>

      <div class="metric card card--interactive">
        <span class="metric__label">Extracted Segments</span>
        <strong class="metric__value">{{ store.totalSegments }}</strong>
        <span class="metric__hint">
          {{ store.totalSegments > 0 ? 'Ready for ULR & notes analysis' : 'Upload a file to segment content' }}
        </span>
      </div>

      <div class="metric card card--interactive">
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

      <div class="metric card card--interactive">
        <span class="metric__label">Revision Plans</span>
        <strong class="metric__value">
          {{
            store.revisionPlans.length > 0
              ? `${store.revisionPlans.length} active`
              : '0 scheduled'
          }}
        </strong>
        <span class="metric__hint">
          {{ store.revisionPlans.length > 0 ? 'Spaced recall schedules' : 'Create a plan before exams' }}
        </span>
      </div>
    </section>

    <div class="workspace-grid">
      <div class="workspace-grid__main">
        <section class="card pathway">
          <div class="section-head">
            <div>
              <p class="section-eyebrow">Adaptive Learning Pathway</p>
              <h2 class="section-title">Continue Learning</h2>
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
              <div class="pathway-row__badge" :class="`pathway-row__badge--${step.accent}`">{{ step.id }}</div>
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

        <section class="card quick-actions" aria-label="Quick actions">
          <div class="section-head">
            <div>
              <p class="section-eyebrow">Quick Actions</p>
              <h2 class="section-title">Jump into a learning mode</h2>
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
              <span class="badge" :class="action.badgeClass">{{ action.tag }}</span>
            </RouterLink>
          </div>
        </section>
      </div>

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
                <span class="badge badge--teal">{{ item.media_type }}</span>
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

.hero {
  background: var(--color-forest);
  color: #ffffff;
  border-radius: var(--radius-lg);
  padding: var(--space-8);
  display: grid;
  grid-template-columns: minmax(0, 1.15fr) minmax(0, 1fr);
  gap: var(--space-6);
  align-items: center;
  box-shadow: var(--shadow-md);
}

.hero__greeting {
  margin: 0 0 var(--space-2);
  font-size: var(--text-sm);
  font-weight: 600;
  color: #f9e6cf;
}

.hero__title {
  margin: 0 0 var(--space-3);
  font-size: var(--text-3xl);
  line-height: 1.14;
  letter-spacing: -0.02em;
  font-weight: 700;
}

.hero__subtitle {
  margin: 0 0 var(--space-5);
  font-size: var(--text-sm);
  color: #cddbd5;
  max-width: 48ch;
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
  border-bottom: 1px solid rgba(255, 255, 255, 0.4);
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
  color: #19221d;
  transition:
    transform var(--duration-fast) var(--ease-standard),
    box-shadow var(--duration-fast) var(--ease-standard);
}

.hero-card:hover {
  transform: translateY(-3px);
  box-shadow: var(--shadow-md);
}

.hero-card--teal {
  background: #ffffff;
}

.hero-card--amber {
  background: #f9e6cf;
}

.hero-card__meta {
  display: flex;
  justify-content: space-between;
  align-items: center;
  font-size: var(--text-xs);
  font-weight: 700;
  color: #526058;
}

.hero-card__title {
  margin: 0;
  font-size: var(--text-base);
  font-weight: 700;
  color: #0e2b26;
}

.hero-card__desc {
  margin: 0;
  font-size: var(--text-xs);
  color: #526058;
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

.pathway-list {
  display: flex;
  flex-direction: column;
  gap: var(--space-3);
}

.pathway-row {
  display: grid;
  grid-template-columns: 42px minmax(0, 1fr) 124px;
  gap: var(--space-4);
  align-items: center;
  padding: var(--space-3) var(--space-4);
  border-radius: var(--radius-md);
  border: 1px solid var(--color-border);
  background: var(--color-surface-subtle);
  color: var(--color-text);
  transition:
    border-color var(--duration-fast) var(--ease-standard),
    background-color var(--duration-fast) var(--ease-standard),
    transform var(--duration-fast) var(--ease-standard);
}

.pathway-row:hover {
  border-color: var(--color-primary);
  background: var(--color-surface);
  transform: translateX(2px);
}

.pathway-row__badge {
  width: 42px;
  height: 42px;
  border-radius: 50%;
  font-size: var(--text-xs);
  font-weight: 700;
  display: inline-flex;
  align-items: center;
  justify-content: center;
}

.pathway-row__badge--teal {
  background: var(--color-teal-soft);
  color: var(--color-teal);
}

.pathway-row__badge--violet {
  background: var(--color-violet-soft);
  color: var(--color-violet);
}

.pathway-row__badge--amber {
  background: var(--color-accent-soft);
  color: var(--color-warning);
}

.pathway-row__badge--cyan {
  background: var(--color-cyan-soft);
  color: var(--color-cyan);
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
  transition: width 350ms var(--ease-standard);
}

.progress-text {
  font-size: var(--text-xs);
  font-weight: 600;
  color: var(--color-text-muted);
  font-variant-numeric: tabular-nums;
}

.actions-row {
  display: flex;
  flex-wrap: wrap;
  gap: var(--space-2);
}

.action-pill {
  display: inline-flex;
  align-items: center;
  gap: var(--space-2);
  min-height: 40px;
  padding: 0.45rem 0.9rem;
  border-radius: var(--radius-pill);
  border: 1px solid var(--color-border);
  background: var(--color-surface-subtle);
  color: var(--color-text);
  font-size: var(--text-sm);
  font-weight: 500;
  transition: border-color var(--duration-fast) var(--ease-standard);
}

.action-pill:hover {
  border-color: var(--color-primary);
}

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
    grid-template-columns: 40px minmax(0, 1fr);
  }

  .pathway-row__progress {
    grid-column: 1 / -1;
  }
}
</style>
