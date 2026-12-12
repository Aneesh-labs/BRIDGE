<script setup lang="ts">
import { computed, onMounted, ref, watch } from 'vue'
import { useRouter } from 'vue-router'
import KatexFormula from '@/components/KatexFormula.vue'
import { generateExplanation, type LearningArtifactPayload } from '@/services/api'
import { useAppStore } from '@/stores/app'

const router = useRouter()
const store = useAppStore()
const topicInput = ref('')
const activeTab = ref<'all' | 'formulas' | 'definitions' | 'summaries'>('all')
const explaining = ref(false)
const explainError = ref<string | null>(null)
const explanationResult = ref<LearningArtifactPayload | null>(null)

const hasRealULR = computed(
  () =>
    store.isAuthenticated &&
    store.ulrKnowledge !== null &&
    (store.ulrKnowledge.concepts.length > 0 ||
      store.ulrKnowledge.definitions.length > 0 ||
      store.ulrKnowledge.equations.length > 0),
)

async function runExplain(topic: string): Promise<void> {
  if (!store.token || !topic.trim()) return
  explaining.value = true
  explainError.value = null
  try {
    explanationResult.value = await generateExplanation(store.token, {
      topic: topic.trim(),
      depth: 'intermediate',
      style: 'conceptual',
      include_derivation: true,
    })
    store.pushToast(`Generated explanation for "${topic.trim()}".`, 'success')
  } catch (err) {
    explainError.value = err instanceof Error ? err.message : 'Unable to generate explanation'
  } finally {
    explaining.value = false
  }
}

function practiseTopic(topic: string): void {
  void router.push({ path: '/practice', query: { topic } })
}

onMounted(() => {
  if (store.isAuthenticated) {
    void store.loadULRKnowledge(store.searchQuery)
  }
})

watch(
  () => store.searchQuery,
  (q) => {
    if (store.isAuthenticated) {
      void store.loadULRKnowledge(q)
    }
  },
)
</script>

<template>
  <div class="library-page">
    <header class="page-head">
      <div>
        <p class="eyebrow">Layer 2 · Teal Knowledge Environment</p>
        <h1>Knowledge Library</h1>
        <p class="lead">
          Structured concepts, definitions, mathematical equations, and source-grounded AI explanations.
        </p>
      </div>
      <RouterLink to="/materials" class="btn btn--primary btn--sm">Upload Material</RouterLink>
    </header>

    <section v-if="store.isAuthenticated" class="card explain-bar">
      <form class="explain-form" @submit.prevent="runExplain(topicInput)">
        <label for="explain-topic" class="sr-only">Topic to explain from your materials</label>
        <input
          id="explain-topic"
          v-model="topicInput"
          type="text"
          placeholder="Ask BRIDGE to explain a concept from your materials..."
          required
        />
        <button type="submit" class="btn btn--primary btn--sm" :disabled="explaining">
          {{ explaining ? 'Generating...' : 'Explain with Gemini' }}
        </button>
      </form>
      <p v-if="explainError" class="err-msg" role="alert">{{ explainError }}</p>

      <div v-if="explanationResult" class="ai-result">
        <div class="ai-result__head">
          <span class="badge badge--teal">{{ explanationResult.artifact_type }}</span>
          <h3>{{ String(explanationResult.content.topic || topicInput) }}</h3>
        </div>
        <p class="ai-summary">{{ String(explanationResult.content.summary || '') }}</p>
        <div
          v-for="(sec, idx) in (explanationResult.content.sections as Array<{ heading?: string; body?: string } | string> || [])"
          :key="idx"
          class="ai-section"
        >
          <h4 v-if="typeof sec !== 'string' && sec.heading">{{ sec.heading }}</h4>
          <p>{{ typeof sec === 'string' ? sec : sec.body }}</p>
        </div>
      </div>
    </section>

    <div v-if="hasRealULR && store.ulrKnowledge" class="ulr-sections">
      <div class="toolbar">
        <div class="tabs" role="tablist" aria-label="Filter knowledge items">
          <button
            v-for="tab in (['all', 'formulas', 'definitions', 'summaries'] as const)"
            :key="tab"
            type="button"
            role="tab"
            :aria-selected="activeTab === tab"
            class="tab-btn"
            :class="{ 'tab-btn--active': activeTab === tab }"
            @click="activeTab = tab"
          >
            {{ tab.charAt(0).toUpperCase() + tab.slice(1) }}
          </button>
        </div>
        <span class="counts-label">
          {{ store.ulrKnowledge.total_equations }} formulas ·
          {{ store.ulrKnowledge.total_definitions }} definitions ·
          {{ store.ulrKnowledge.total_questions }} practice MCQs
        </span>
      </div>

      <div class="concept-grid">
        <template v-if="activeTab === 'all' || activeTab === 'formulas'">
          <article v-for="eq in store.ulrKnowledge.equations" :key="eq.id" class="card card--interactive concept-card">
            <div class="concept-card__top">
              <span class="badge badge--cyan">{{ eq.name || 'Formula' }}</span>
              <span class="provenance">{{ eq.source_ref?.filename || 'Analyzed material' }}</span>
            </div>
            <KatexFormula :expression="eq.expression" display-mode />
            <p v-if="eq.context" class="definition">{{ eq.context }}</p>
            <div v-if="eq.variables?.length" class="card-actions">
              <span v-for="v in eq.variables" :key="v" class="badge">{{ v }}</span>
            </div>
          </article>
        </template>

        <template v-if="activeTab === 'all' || activeTab === 'definitions'">
          <article v-for="d in store.ulrKnowledge.definitions" :key="d.id" class="card card--interactive concept-card">
            <div class="concept-card__top">
              <span class="badge badge--ok">Definition</span>
              <span class="provenance">{{ d.source_ref?.filename || 'Analyzed material' }}</span>
            </div>
            <h2>{{ d.term }}</h2>
            <p class="definition">{{ d.statement }}</p>
            <div class="card-actions">
              <button type="button" class="btn btn--secondary btn--sm" @click="runExplain(d.term)">Explain deeper</button>
              <button type="button" class="btn btn--primary btn--sm" @click="practiseTopic(d.term)">Practise</button>
            </div>
          </article>
        </template>

        <template v-if="activeTab === 'all' || activeTab === 'summaries'">
          <article v-for="s in (store.ulrKnowledge.summaries || [])" :key="s.source_id" class="card card--interactive concept-card">
            <div class="concept-card__top">
              <span class="badge badge--teal">Summary</span>
              <span class="provenance">{{ s.filename }}</span>
            </div>
            <h2>{{ s.title || s.filename }}</h2>
            <p class="definition">{{ s.central_idea }}</p>
          </article>
        </template>
      </div>
    </div>

    <div v-else class="ulr-sections">
      <div class="notice card" role="note">
        <strong>ULR Schema Preview:</strong>
        {{ ' ' }}
        <span>
          {{
            store.isAuthenticated
              ? 'Go to My Materials and click "Analyse Notes" on any PDF to extract formulas, definitions, and summaries.'
              : 'Sign in and analyze study materials to inspect extracted formulas and definitions here.'
          }}
        </span>
      </div>

      <div class="concept-grid">
        <article class="card card--interactive concept-card">
          <div class="concept-card__top">
            <span class="badge badge--teal">Information Theory</span>
            <span class="provenance">Illustrative Sample</span>
          </div>
          <h2>Shannon Entropy</h2>
          <p class="definition">
            Quantifies the expected information content of a discrete random variable over its probability distribution.
          </p>
          <KatexFormula expression="H(X) = -\sum_{i=1}^{n} P(x_i)\log_2 P(x_i)" display-mode />
        </article>

        <article class="card card--interactive concept-card">
          <div class="concept-card__top">
            <span class="badge badge--teal">Classical Mechanics</span>
            <span class="provenance">Illustrative Sample</span>
          </div>
          <h2>Newton's Second Law</h2>
          <p class="definition">
            The net force acting on a body equals the time rate of change of its linear momentum.
          </p>
          <KatexFormula expression="\vec{F}_{\text{net}} = \frac{d\vec{p}}{dt} = m\vec{a}" display-mode />
        </article>
      </div>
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
  color: var(--color-teal);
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

.explain-form {
  display: flex;
  gap: var(--space-3);
  flex-wrap: wrap;
}

.explain-form input {
  flex: 1;
  min-width: 240px;
  min-height: 40px;
  padding: 0.5rem 0.9rem;
  border-radius: var(--radius-sm);
  border: 1px solid var(--color-border-strong);
  background: var(--color-surface);
  font-size: var(--text-sm);
}

.err-msg {
  margin: var(--space-2) 0 0;
  color: var(--color-error);
  font-size: var(--text-sm);
}

.ai-result {
  margin-top: var(--space-4);
  padding-top: var(--space-4);
  border-top: 1px solid var(--color-border);
}

.ai-result__head {
  display: flex;
  align-items: center;
  gap: var(--space-3);
  margin-bottom: var(--space-2);
}

.ai-result__head h3 {
  margin: 0;
}

.ai-summary {
  margin: 0 0 var(--space-3);
  font-size: var(--text-sm);
}

.ai-section h4 {
  margin: var(--space-3) 0 0.25rem;
  font-size: var(--text-sm);
}

.ai-section p {
  margin: 0;
  font-size: var(--text-sm);
  color: var(--color-text-muted);
}

.ulr-sections {
  display: flex;
  flex-direction: column;
  gap: var(--space-5);
}

.toolbar {
  display: flex;
  align-items: center;
  justify-content: space-between;
  flex-wrap: wrap;
  gap: var(--space-3);
}

.tabs {
  display: inline-flex;
  gap: var(--space-1);
  padding: 0.25rem;
  background: var(--color-surface-muted);
  border-radius: var(--radius-pill);
}

.tab-btn {
  min-height: 36px;
  padding: 0.35rem 0.9rem;
  border: none;
  border-radius: var(--radius-pill);
  background: transparent;
  font-size: var(--text-xs);
  font-weight: 600;
  color: var(--color-text-muted);
  cursor: pointer;
}

.tab-btn--active {
  background: var(--color-surface);
  color: var(--color-primary);
  box-shadow: var(--shadow-sm);
}

.counts-label {
  font-size: var(--text-xs);
  color: var(--color-text-muted);
}

.notice {
  background: var(--color-teal-soft);
  border-color: var(--color-teal);
  font-size: var(--text-sm);
}

.concept-grid {
  display: grid;
  grid-template-columns: repeat(auto-fit, minmax(300px, 1fr));
  gap: var(--space-5);
}

.concept-card {
  display: flex;
  flex-direction: column;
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

.card-actions {
  margin-top: var(--space-4);
  display: flex;
  flex-wrap: wrap;
  gap: var(--space-2);
}
</style>
