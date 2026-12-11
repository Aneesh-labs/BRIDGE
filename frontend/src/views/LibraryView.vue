<script setup lang="ts">
import { computed, onMounted, ref, watch } from 'vue'
import KatexFormula from '@/components/KatexFormula.vue'
import { generateExplanation, type LearningArtifactPayload } from '@/services/api'
import { useAppStore } from '@/stores/app'

const store = useAppStore()
const topicInput = ref('')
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
        <p class="eyebrow">Layer 2 · Universal Learning Representation</p>
        <h1>Knowledge Library</h1>
        <p class="lead">
          Structured concepts, definitions, equations, and AI explanations grounded in your uploaded materials.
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
          placeholder="Ask BRIDGE to explain a concept from your materials (e.g. Uniform Circular Motion)..."
          required
        />
        <button type="submit" class="btn btn--primary btn--sm" :disabled="explaining">
          {{ explaining ? 'Generating...' : 'Explain with Gemini' }}
        </button>
      </form>
      <p v-if="explainError" class="err-msg" role="alert">{{ explainError }}</p>

      <div v-if="explanationResult" class="ai-result">
        <div class="ai-result__head">
          <span class="badge badge--ok">{{ explanationResult.artifact_type }}</span>
          <h3>{{ String(explanationResult.content.topic || topicInput) }}</h3>
        </div>
        <p class="ai-summary">{{ String(explanationResult.content.summary || '') }}</p>
        <div
          v-for="(sec, idx) in (explanationResult.content.sections as Array<{ heading?: string; body?: string }> || [])"
          :key="idx"
          class="ai-section"
        >
          <h4>{{ sec.heading }}</h4>
          <p>{{ sec.body }}</p>
        </div>
      </div>
    </section>

    <div v-if="hasRealULR && store.ulrKnowledge" class="ulr-sections">
      <div class="notice card" role="status">
        <strong>Live ULR Knowledge:</strong>
        <span>
          Showing <strong>{{ store.ulrKnowledge.total_concepts }}</strong> concepts,
          <strong>{{ store.ulrKnowledge.total_definitions }}</strong> definitions, and
          <strong>{{ store.ulrKnowledge.total_equations }}</strong> equations across
          <strong>{{ store.ulrKnowledge.source_count }}</strong> uploaded source(s).
        </span>
      </div>

      <div class="concept-grid">
        <article v-for="c in store.ulrKnowledge.concepts" :key="c.id" class="card concept-card">
          <div class="concept-card__top">
            <span class="badge badge--accent">Concept</span>
            <span class="provenance">{{ c.source_ref?.filename || 'Uploaded material' }}</span>
          </div>
          <h2>{{ c.title }}</h2>
          <p class="definition">{{ c.summary }}</p>
          <button
            type="button"
            class="btn btn--secondary btn--sm explain-btn"
            :disabled="explaining"
            @click="runExplain(c.title)"
          >
            Explain Concept
          </button>
        </article>

        <article v-for="d in store.ulrKnowledge.definitions" :key="d.id" class="card concept-card">
          <div class="concept-card__top">
            <span class="badge badge--ok">Definition</span>
            <span class="provenance">{{ d.source_ref?.filename || 'Uploaded material' }}</span>
          </div>
          <h2>{{ d.term }}</h2>
          <p class="definition">{{ d.statement }}</p>
        </article>

        <article v-for="eq in store.ulrKnowledge.equations" :key="eq.id" class="card concept-card">
          <div class="concept-card__top">
            <span class="badge">Equation</span>
            <span class="provenance">{{ eq.source_ref?.filename || 'Uploaded material' }}</span>
          </div>
          <KatexFormula :expression="eq.expression" display-mode />
          <p v-if="eq.context" class="definition">{{ eq.context }}</p>
        </article>
      </div>
    </div>

    <div v-else class="ulr-sections">
      <div class="notice card" role="note">
        <strong>ULR Schema Preview:</strong>
        <span>
          {{
            store.isAuthenticated
              ? 'Upload a PDF, DOCX, or Markdown file to populate your live Knowledge Library.'
              : 'Sign in and upload study materials to inspect extracted ULR concepts here.'
          }}
        </span>
      </div>

      <div class="concept-grid">
        <article class="card concept-card">
          <div class="concept-card__top">
            <span class="badge badge--accent">Information Theory</span>
            <span class="provenance">Illustrative Sample</span>
          </div>
          <h2>Shannon Entropy</h2>
          <p class="definition">
            Quantifies the expected information content of a discrete random variable over its probability distribution.
          </p>
          <KatexFormula expression="H(X) = -\sum_{i=1}^{n} P(x_i)\log_2 P(x_i)" display-mode />
        </article>

        <article class="card concept-card">
          <div class="concept-card__top">
            <span class="badge badge--accent">Classical Mechanics</span>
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

.explain-form {
  display: flex;
  gap: var(--space-3);
  flex-wrap: wrap;
}

.explain-form input {
  flex: 1;
  min-width: 240px;
  padding: 0.55rem 0.9rem;
  border-radius: var(--radius-sm);
  border: 1px solid var(--color-border-strong);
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

.notice {
  background: var(--color-primary-soft);
  border-color: #c2ded8;
  font-size: var(--text-sm);
  color: var(--color-forest-deep);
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

.explain-btn {
  margin-top: var(--space-4);
  align-self: flex-start;
}
</style>
