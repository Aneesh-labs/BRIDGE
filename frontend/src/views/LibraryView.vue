<script setup lang="ts">
import { computed } from 'vue'
import KatexFormula from '@/components/KatexFormula.vue'
import { useAppStore } from '@/stores/app'

const store = useAppStore()

interface SampleConcept {
  id: string
  subject: string
  title: string
  definition: string
  formula: string
  prerequisites: string[]
  provenance: string
}

const schemaShowcase: SampleConcept[] = [
  {
    id: 'ulr-entropy',
    subject: 'Information Theory',
    title: 'Shannon Entropy',
    definition:
      'Quantifies the expected information content (uncertainty) of a discrete random variable over its probability distribution.',
    formula: 'H(X) = -\\sum_{i=1}^{n} P(x_i)\\log_2 P(x_i)',
    prerequisites: ['Probability Distribution', 'Logarithms'],
    provenance: 'ULR Schema Reference · Illustrative Sample',
  },
  {
    id: 'ulr-newton',
    subject: 'Classical Mechanics',
    title: "Newton's Second Law",
    definition:
      'The net force acting on a body equals the time rate of change of its linear momentum.',
    formula: '\\vec{F}_{\\text{net}} = \\frac{d\\vec{p}}{dt} = m\\vec{a}',
    prerequisites: ['Momentum', 'Acceleration'],
    provenance: 'ULR Schema Reference · Illustrative Sample',
  },
]

const filteredConcepts = computed(() => {
  const q = store.searchQuery.trim().toLowerCase()
  if (!q) return schemaShowcase
  return schemaShowcase.filter(
    (c) =>
      c.title.toLowerCase().includes(q) ||
      c.subject.toLowerCase().includes(q) ||
      c.definition.toLowerCase().includes(q),
  )
})
</script>

<template>
  <div class="library-page">
    <header class="page-head">
      <div>
        <p class="eyebrow">Layer 2 · Universal Learning Representation</p>
        <h1>Knowledge Library</h1>
        <p class="lead">
          Structured definitions, mathematical derivations, and prerequisite links extracted from your materials.
        </p>
      </div>
      <RouterLink to="/materials" class="btn btn--primary btn--sm">Upload Material</RouterLink>
    </header>

    <div class="notice card" role="note">
      <strong>ULR Schema Preview:</strong>
      <span>
        Your session currently tracks <strong>{{ store.materials.length }}</strong> uploaded source(s)
        with <strong>{{ store.totalExtractedConcepts }}</strong> extracted concepts.
        The cards below illustrate the ULR concept format with KaTeX rendering while backend ULR list endpoints are being connected in Stage 5.3.
      </span>
    </div>

    <div class="concept-grid">
      <article v-for="concept in filteredConcepts" :key="concept.id" class="card concept-card">
        <div class="concept-card__top">
          <span class="badge badge--accent">{{ concept.subject }}</span>
          <span class="provenance">{{ concept.provenance }}</span>
        </div>
        <h2>{{ concept.title }}</h2>
        <p class="definition">{{ concept.definition }}</p>
        <KatexFormula :expression="concept.formula" display-mode />
        <div class="prereqs">
          <span class="prereqs__label">Prerequisites:</span>
          <span v-for="pre in concept.prerequisites" :key="pre" class="badge">{{ pre }}</span>
        </div>
      </article>
    </div>
  </div>
</template>

<style scoped>
.library-page {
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
}

.notice {
  background: var(--color-primary-soft);
  border-color: #c2ded8;
  font-size: var(--text-sm);
  color: var(--color-forest-deep);
}

.concept-grid {
  display: grid;
  grid-template-columns: repeat(auto-fit, minmax(320px, 1fr));
  gap: var(--space-5);
}

.concept-card__top {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: var(--space-2);
  margin-bottom: var(--space-3);
}

.provenance {
  font-size: var(--text-xs);
  color: var(--color-text-subtle);
}

.concept-card h2 {
  margin: 0 0 var(--space-2);
  font-size: var(--text-lg);
}

.definition {
  margin: 0;
  font-size: var(--text-sm);
  color: var(--color-text-muted);
}

.prereqs {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: var(--space-2);
  margin-top: var(--space-3);
}

.prereqs__label {
  font-size: var(--text-xs);
  font-weight: 600;
  color: var(--color-text-subtle);
}
</style>
