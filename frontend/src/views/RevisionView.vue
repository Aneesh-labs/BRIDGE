<script setup lang="ts">
import { onMounted, ref } from 'vue'
import { createRevisionPlan } from '@/services/api'
import { useAppStore } from '@/stores/app'

const store = useAppStore()
const defaultDate = new Date(Date.now() + 7 * 86400000).toISOString().slice(0, 10)
const examDate = ref(defaultDate)
const hoursPerDay = ref(1.5)
const creating = ref(false)
const planError = ref<string | null>(null)

async function handleCreatePlan(): Promise<void> {
  if (!store.token) return
  creating.value = true
  planError.value = null
  try {
    const plan = await createRevisionPlan(store.token, {
      exam_date: examDate.value,
      hours_per_day: hoursPerDay.value,
    })
    store.revisionPlans = [plan, ...store.revisionPlans]
    store.pushToast(`Created revision plan (${plan.tasks.length} tasks).`, 'success')
  } catch (err) {
    planError.value = err instanceof Error ? err.message : 'Unable to create revision plan'
  } finally {
    creating.value = false
  }
}

onMounted(() => {
  if (store.isAuthenticated) {
    void store.loadRevisionPlans()
  }
})
</script>

<template>
  <div class="revision-page">
    <header class="page-head">
      <p class="eyebrow">Layer 3 · Spaced Recall</p>
      <h1>Revision</h1>
      <p class="lead">
        Build deterministic revision schedules from your uploaded materials before your exam date.
      </p>
    </header>

    <section v-if="store.isAuthenticated" class="card">
      <h2>Create Revision Schedule</h2>
      <form class="plan-form" @submit.prevent="handleCreatePlan">
        <div class="field">
          <label for="exam-date">Exam Date</label>
          <input id="exam-date" v-model="examDate" type="date" required />
        </div>
        <div class="field">
          <label for="hours-day">Hours / Day</label>
          <input id="hours-day" v-model.number="hoursPerDay" type="number" min="0.5" max="16" step="0.5" required />
        </div>
        <button type="submit" class="btn btn--primary btn--sm" :disabled="creating">
          {{ creating ? 'Planning...' : 'Generate Plan' }}
        </button>
      </form>
      <p v-if="planError" class="err-msg" role="alert">{{ planError }}</p>
    </section>

    <section v-if="store.revisionPlans.length > 0" class="plans-list">
      <article v-for="plan in store.revisionPlans" :key="plan.plan_id" class="card">
        <div class="plan-head">
          <h2>Exam: {{ plan.exam_date }}</h2>
          <span class="badge badge--ok">{{ plan.hours_per_day }}h/day</span>
        </div>
        <p class="plan-rationale">{{ plan.rationale }}</p>
        <div class="timeline">
          <div v-for="(task, idx) in plan.tasks" :key="idx" class="timeline-item">
            <span class="badge badge--accent">{{ task.scheduled_date }}</span>
            <h3>{{ task.concept }}</h3>
            <p>{{ task.estimated_minutes }} mins · {{ task.rationale }}</p>
          </div>
        </div>
      </article>
    </section>

    <section v-else class="card empty-state">
      <h2>No revision items scheduled yet</h2>
      <p>
        Upload study materials and generate a schedule above to distribute concepts across your available study days.
      </p>
      <div class="empty-actions">
        <RouterLink to="/materials" class="btn btn--primary btn--sm">Upload Material</RouterLink>
        <RouterLink to="/practice" class="btn btn--secondary btn--sm">Go to Practice</RouterLink>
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

.plan-form {
  display: flex;
  align-items: flex-end;
  flex-wrap: wrap;
  gap: var(--space-4);
  margin-top: var(--space-3);
}

.field {
  display: flex;
  flex-direction: column;
  gap: 0.25rem;
}

.field label {
  font-size: var(--text-xs);
  font-weight: 600;
}

.field input {
  padding: 0.5rem 0.75rem;
  border-radius: var(--radius-sm);
  border: 1px solid var(--color-border-strong);
  font-size: var(--text-sm);
}

.err-msg {
  margin: var(--space-2) 0 0;
  color: var(--color-error);
  font-size: var(--text-sm);
}

.plans-list {
  display: flex;
  flex-direction: column;
  gap: var(--space-4);
}

.plan-head {
  display: flex;
  align-items: center;
  justify-content: space-between;
  margin-bottom: var(--space-2);
}

.plan-head h2 {
  margin: 0;
  font-size: var(--text-lg);
}

.plan-rationale {
  margin: 0 0 var(--space-4);
  font-size: var(--text-sm);
  color: var(--color-text-muted);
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

.timeline {
  display: grid;
  grid-template-columns: repeat(auto-fit, minmax(210px, 1fr));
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
