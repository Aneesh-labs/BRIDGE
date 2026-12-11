<script setup lang="ts">
const intervals = [
  { window: 'Day 1', label: 'Initial Reconstruction', status: 'Immediate recall after material ingestion' },
  { window: 'Day 3', label: 'First Reinforcement', status: 'Verify core definitions & boundary conditions' },
  { window: 'Day 7', label: 'Synthesis Check', status: 'Connect prerequisites & worked derivations' },
  { window: 'Day 21', label: 'Long-Term Retention', status: 'Mixed-topic application check' },
]
</script>

<template>
  <div class="revision-page">
    <header class="page-head">
      <p class="eyebrow">Layer 3 · Spaced Recall</p>
      <h1>Revision</h1>
      <p class="lead">
        Your spaced-revision queue is currently empty. Upload materials and complete practice checks to schedule intervals.
      </p>
    </header>

    <section class="card empty-state">
      <h2>No revision items due today</h2>
      <p>
        Once you upload study materials and complete concept checks, BRIDGE will schedule targeted review windows below.
      </p>
      <div class="empty-actions">
        <RouterLink to="/materials" class="btn btn--primary btn--sm">Upload Material</RouterLink>
        <RouterLink to="/practice" class="btn btn--secondary btn--sm">Go to Practice</RouterLink>
      </div>
    </section>

    <section class="card">
      <h2 class="section-title">How Spaced Intervals Work</h2>
      <div class="timeline">
        <div v-for="step in intervals" :key="step.window" class="timeline-item">
          <span class="badge badge--accent">{{ step.window }}</span>
          <h3>{{ step.label }}</h3>
          <p>{{ step.status }}</p>
        </div>
      </div>
    </section>
  </div>
</template>

<style scoped>
.revision-page {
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

.empty-state h2 {
  margin: 0 0 var(--space-2);
  font-size: var(--text-lg);
}

.empty-state p {
  margin: 0 0 var(--space-4);
  font-size: var(--text-sm);
  color: var(--color-text-muted);
  max-width: 58ch;
}

.empty-actions {
  display: flex;
  flex-wrap: wrap;
  gap: var(--space-3);
}

.section-title {
  margin: 0 0 var(--space-4);
  font-size: var(--text-lg);
}

.timeline {
  display: grid;
  grid-template-columns: repeat(auto-fit, minmax(200px, 1fr));
  gap: var(--space-4);
}

.timeline-item {
  padding: var(--space-4);
  border: 1px solid var(--color-border);
  border-radius: var(--radius-sm);
  background: var(--color-surface-subtle);
}

.timeline-item h3 {
  margin: var(--space-2) 0 0.25rem;
  font-size: var(--text-sm);
}

.timeline-item p {
  margin: 0;
  font-size: var(--text-xs);
  color: var(--color-text-muted);
}
</style>
