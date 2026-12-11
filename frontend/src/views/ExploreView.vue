<script setup lang="ts">
import { ref } from 'vue'
import KatexFormula from '@/components/KatexFormula.vue'

interface ConceptNode {
  id: string
  title: string
  role: string
  summary: string
  formula?: string
  related: string[]
}

const nodes: ConceptNode[] = [
  {
    id: 'energy',
    title: 'Conservation of Energy',
    role: 'Foundational Principle',
    summary: 'Total mechanical energy remains constant in an isolated system with only conservative forces.',
    formula: 'K_i + U_i = K_f + U_f',
    related: ['Work-Energy Theorem', 'Potential Energy'],
  },
  {
    id: 'work-energy',
    title: 'Work-Energy Theorem',
    role: 'Derived Relation',
    summary: 'Net work performed on an object equals its change in kinetic energy.',
    formula: 'W_{\\text{net}} = \\Delta K = \\frac{1}{2}mv_f^2 - \\frac{1}{2}mv_i^2',
    related: ['Conservation of Energy', "Newton's Second Law"],
  },
  {
    id: 'potential',
    title: 'Potential Energy',
    role: 'State Function',
    summary: 'Energy stored due to configuration in a conservative force field.',
    formula: 'U(x) = -\\int F(x)\\,dx',
    related: ['Conservation of Energy'],
  },
]

const selectedId = ref(nodes[0].id)
</script>

<template>
  <div class="explore-page">
    <header class="page-head">
      <p class="eyebrow">ULR Concept Map · Illustrative Preview</p>
      <h1>Explore Concepts</h1>
      <p class="lead">
        Inspect prerequisites, derivations, and connected principles across your knowledge representation.
      </p>
    </header>

    <div class="explore-layout">
      <section class="card map-panel" aria-label="Concept nodes">
        <h2>Concept Relations</h2>
        <div class="node-list">
          <button
            v-for="node in nodes"
            :key="node.id"
            type="button"
            class="node-btn"
            :class="{ 'node-btn--active': selectedId === node.id }"
            @click="selectedId = node.id"
          >
            <span class="node-btn__role">{{ node.role }}</span>
            <strong class="node-btn__title">{{ node.title }}</strong>
          </button>
        </div>
      </section>

      <section
        v-for="active in nodes.filter((n) => n.id === selectedId)"
        :key="active.id"
        class="card detail-panel"
      >
        <span class="badge badge--accent">{{ active.role }}</span>
        <h2>{{ active.title }}</h2>
        <p class="detail-summary">{{ active.summary }}</p>
        <KatexFormula v-if="active.formula" :expression="active.formula" display-mode />
        <div class="connected">
          <h3>Connected Concepts</h3>
          <div class="connected-pills">
            <span v-for="rel in active.related" :key="rel" class="badge">{{ rel }}</span>
          </div>
        </div>
      </section>
    </div>
  </div>
</template>

<style scoped>
.explore-page {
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

.explore-layout {
  display: grid;
  grid-template-columns: minmax(260px, 1fr) minmax(0, 1.6fr);
  gap: var(--space-6);
  align-items: start;
}

.map-panel h2,
.detail-panel h2 {
  margin: 0 0 var(--space-4);
  font-size: var(--text-lg);
}

.node-list {
  display: flex;
  flex-direction: column;
  gap: var(--space-2);
}

.node-btn {
  text-align: left;
  padding: var(--space-3) var(--space-4);
  border-radius: var(--radius-sm);
  border: 1px solid var(--color-border);
  background: var(--color-surface-subtle);
  cursor: pointer;
  display: flex;
  flex-direction: column;
  gap: 0.2rem;
}

.node-btn--active {
  border-color: var(--color-primary);
  background: var(--color-primary-soft);
}

.node-btn__role {
  font-size: var(--text-xs);
  color: var(--color-text-subtle);
}

.node-btn__title {
  font-size: var(--text-sm);
  color: var(--color-text);
}

.detail-panel h2 {
  margin-top: var(--space-3);
  margin-bottom: var(--space-2);
}

.detail-summary {
  margin: 0;
  font-size: var(--text-sm);
  color: var(--color-text-muted);
}

.connected h3 {
  margin: var(--space-4) 0 var(--space-2);
  font-size: var(--text-sm);
}

.connected-pills {
  display: flex;
  flex-wrap: wrap;
  gap: var(--space-2);
}

@media (max-width: 820px) {
  .explore-layout {
    grid-template-columns: 1fr;
  }
}
</style>
