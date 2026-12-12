<script setup lang="ts">
import { computed, onMounted, ref } from 'vue'
import KatexFormula from '@/components/KatexFormula.vue'
import { useAppStore } from '@/stores/app'

interface ConceptNode {
  id: string
  title: string
  role: string
  summary: string
  formula?: string
  related: string[]
}

const store = useAppStore()

const fallbackNodes: ConceptNode[] = [
  {
    id: 'kinematics',
    title: 'Uniformly Accelerated Motion',
    role: 'Kinematics Core',
    summary: 'Position evolves quadratically with time when acceleration is constant.',
    formula: 'x(t) = v_0 t + \\frac{1}{2} a t^2',
    related: ['Velocity-Time Graph', "Newton's Second Law"],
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
    id: 'energy',
    title: 'Conservation of Energy',
    role: 'Foundational Principle',
    summary: 'Total mechanical energy remains constant in an isolated system with only conservative forces.',
    formula: 'K_i + U_i = K_f + U_f',
    related: ['Work-Energy Theorem'],
  },
]

const nodes = computed<ConceptNode[]>(() => {
  if (store.ulrKnowledge && store.ulrKnowledge.concepts.length > 0) {
    return store.ulrKnowledge.concepts.slice(0, 20).map((c) => ({
      id: c.id,
      title: c.title,
      role: c.source_ref?.filename || 'Analyzed Concept',
      summary: c.summary || 'Extracted from your analyzed study material.',
      related: [...(c.prerequisites || []), ...(c.related_to || [])],
    }))
  }
  return fallbackNodes
})

const selectedId = ref<string>('kinematics')
const activeNode = computed(() => nodes.value.find((n) => n.id === selectedId.value) || nodes.value[0])

// Interactive Kinematics Plotter: x(t) = v0 * t + 0.5 * a * t^2 for t in [0, 5]
const v0 = ref(2)
const accel = ref(1.5)

const plotPoints = computed(() => {
  const pts: Array<{ t: number; x: number }> = []
  for (let i = 0; i <= 25; i++) {
    const t = (i / 25) * 5
    const x = v0.value * t + 0.5 * accel.value * t * t
    pts.push({ t, x })
  }
  return pts
})

const maxY = computed(() => Math.max(10, ...plotPoints.value.map((p) => Math.abs(p.x))))

const svgPolyline = computed(() =>
  plotPoints.value
    .map((p) => {
      const px = 28 + (p.t / 5) * 260
      const py = 120 - (p.x / maxY.value) * 90
      return `${px.toFixed(1)},${Math.max(12, Math.min(148, py)).toFixed(1)}`
    })
    .join(' '),
)

onMounted(() => {
  if (store.isAuthenticated && !store.ulrKnowledge) {
    void store.loadULRKnowledge()
  }
})
</script>

<template>
  <div class="explore-page">
    <header class="page-head">
      <p class="eyebrow">Layer 2 · Violet Exploration Studio</p>
      <h1>Explore Concepts</h1>
      <p class="lead">
        Navigate concept relationships, mathematical equations, and interactive physics plots.
      </p>
    </header>

    <div class="explore-layout">
      <section class="card map-panel" aria-label="Concept nodes">
        <h2>Concept Map</h2>
        <div class="node-list">
          <button
            v-for="node in nodes"
            :key="node.id"
            type="button"
            class="node-btn"
            :class="{ 'node-btn--active': activeNode?.id === node.id }"
            @click="selectedId = node.id"
          >
            <span class="node-btn__role">{{ node.role }}</span>
            <strong class="node-btn__title">{{ node.title }}</strong>
          </button>
        </div>
      </section>

      <div class="explore-right">
        <section v-if="activeNode" class="card detail-panel">
          <span class="badge badge--violet">{{ activeNode.role }}</span>
          <h2>{{ activeNode.title }}</h2>
          <p class="detail-summary">{{ activeNode.summary }}</p>
          <KatexFormula v-if="activeNode.formula" :expression="activeNode.formula" display-mode />
          <div v-if="activeNode.related.length > 0" class="connected">
            <h3>Connected Concepts</h3>
            <div class="connected-pills">
              <span v-for="rel in activeNode.related" :key="rel" class="badge badge--violet">{{ rel }}</span>
            </div>
          </div>
          <div class="detail-actions">
            <RouterLink
              :to="{ path: '/practice', query: { topic: activeNode.title } }"
              class="btn btn--violet btn--sm"
            >
              Practise this concept
            </RouterLink>
          </div>
        </section>

        <!-- Interactive Mathematical Plotter -->
        <section class="card plotter-panel" aria-label="Interactive kinematics equation explorer">
          <div class="plotter-head">
            <div>
              <span class="badge badge--violet">Interactive Mathematics</span>
              <h2>Kinematics Position Plotter</h2>
            </div>
            <KatexFormula expression="x(t) = v_0 t + \frac{1}{2}at^2" />
          </div>

          <div class="sliders">
            <label class="slider-field">
              <span>Initial Velocity <KatexFormula expression="v_0" />: <strong>{{ v0.toFixed(1) }} m/s</strong></span>
              <input v-model.number="v0" type="range" min="-5" max="10" step="0.5" />
            </label>
            <label class="slider-field">
              <span>Acceleration <KatexFormula expression="a" />: <strong>{{ accel.toFixed(1) }} m/s²</strong></span>
              <input v-model.number="accel" type="range" min="-4" max="6" step="0.5" />
            </label>
          </div>

          <svg viewBox="0 0 310 160" class="plot-svg" role="img" aria-label="Position versus time graph">
            <line x1="28" y1="120" x2="292" y2="120" stroke="currentColor" stroke-opacity="0.3" stroke-width="1" />
            <line x1="28" y1="15" x2="28" y2="145" stroke="currentColor" stroke-opacity="0.3" stroke-width="1" />
            <polyline fill="none" stroke="var(--color-violet)" stroke-width="2.6" stroke-linecap="round" :points="svgPolyline" />
            <text x="278" y="136" font-size="10" fill="currentColor" opacity="0.65">t (s)</text>
            <text x="6" y="22" font-size="10" fill="currentColor" opacity="0.65">x (m)</text>
          </svg>
        </section>
      </div>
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
  color: var(--color-violet);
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
  grid-template-columns: minmax(250px, 1fr) minmax(0, 1.7fr);
  gap: var(--space-6);
  align-items: start;
}

.explore-right {
  display: flex;
  flex-direction: column;
  gap: var(--space-6);
}

.map-panel h2,
.detail-panel h2,
.plotter-panel h2 {
  margin: 0 0 var(--space-3);
  font-size: var(--text-lg);
}

.node-list {
  display: flex;
  flex-direction: column;
  gap: var(--space-2);
}

.node-btn {
  text-align: left;
  min-height: 44px;
  padding: var(--space-3) var(--space-4);
  border-radius: var(--radius-sm);
  border: 1px solid var(--color-border);
  background: var(--color-surface-subtle);
  cursor: pointer;
  display: flex;
  flex-direction: column;
  gap: 0.2rem;
  transition: border-color var(--duration-fast) var(--ease-standard);
}

.node-btn--active {
  border-color: var(--color-violet);
  background: var(--color-violet-soft);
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

.detail-actions {
  margin-top: var(--space-4);
}

.plotter-head {
  display: flex;
  align-items: center;
  justify-content: space-between;
  flex-wrap: wrap;
  gap: var(--space-3);
}

.plotter-head h2 {
  margin: var(--space-1) 0 0;
}

.sliders {
  display: grid;
  grid-template-columns: repeat(auto-fit, minmax(200px, 1fr));
  gap: var(--space-4);
  margin: var(--space-4) 0;
}

.slider-field {
  display: flex;
  flex-direction: column;
  gap: 0.35rem;
  font-size: var(--text-xs);
}

.slider-field input {
  accent-color: var(--color-violet);
}

.plot-svg {
  width: 100%;
  max-height: 200px;
  background: var(--color-surface-subtle);
  border: 1px solid var(--color-border);
  border-radius: var(--radius-sm);
}

@media (max-width: 820px) {
  .explore-layout {
    grid-template-columns: 1fr;
  }
}
</style>
