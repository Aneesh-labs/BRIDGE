<script setup lang="ts">
import { computed, onMounted, ref } from 'vue'
import { useRoute } from 'vue-router'
import KatexFormula from '@/components/KatexFormula.vue'
import RichMathText from '@/components/RichMathText.vue'
import {
  generateQuiz,
  startPracticeSession,
  submitQuizAnswers,
  type QuizSubmitResponse,
} from '@/services/api'
import { useAppStore } from '@/stores/app'

interface GeneratedQuestion {
  question_id: string
  question_type: string
  prompt: string
  options: string[]
  concept?: string
  difficulty?: string
  source_reference?: string
}

const route = useRoute()
const store = useAppStore()

const selectedSourceIds = ref<string[]>([])
const bankCount = ref(20)

const topic = ref(typeof route.query.topic === 'string' ? route.query.topic : '')
const questionCount = ref(3)
const difficulty = ref<'easy' | 'medium' | 'hard'>('medium')
const generating = ref(false)
const submitting = ref(false)
const quizError = ref<string | null>(null)
const quizArtifactId = ref<string | null>(null)
const quizTitle = ref('')
const questions = ref<GeneratedQuestion[]>([])
const answers = ref<Record<string, string>>({})
const evaluation = ref<QuizSubmitResponse | null>(null)

// Fallback sample for unauthenticated visitors
const selectedSample = ref<number | null>(null)
const sampleSubmitted = ref(false)

const analyzedMaterials = computed(() =>
  store.materials.filter((m) => m.analyzed && (m.question_bank_count ?? 0) > 0),
)

function toggleMaterial(sourceId: string): void {
  if (selectedSourceIds.value.includes(sourceId)) {
    selectedSourceIds.value = selectedSourceIds.value.filter((id) => id !== sourceId)
  } else if (selectedSourceIds.value.length < 3) {
    selectedSourceIds.value = [...selectedSourceIds.value, sourceId]
  } else {
    store.pushToast('Select up to 3 PDFs for a practice session.', 'info')
  }
}

async function handleStartBankPractice(): Promise<void> {
  if (!store.token || selectedSourceIds.value.length === 0) return
  generating.value = true
  quizError.value = null
  evaluation.value = null
  answers.value = {}
  try {
    const res = await startPracticeSession(store.token, {
      source_ids: selectedSourceIds.value,
      count: bankCount.value,
    })
    quizArtifactId.value = res.artifact_id
    quizTitle.value = String(res.content.source_label || 'Multi-PDF Practice')
    questions.value = (res.content.questions as GeneratedQuestion[]) || []
    store.pushToast(`Loaded ${questions.value.length} curated questions.`, 'success')
  } catch (err) {
    quizError.value = err instanceof Error ? err.message : 'Unable to start practice session'
  } finally {
    generating.value = false
  }
}

async function handleGenerateQuiz(): Promise<void> {
  if (!store.token || !topic.value.trim()) return
  generating.value = true
  quizError.value = null
  evaluation.value = null
  answers.value = {}
  try {
    const res = await generateQuiz(store.token, {
      topic: topic.value.trim(),
      count: questionCount.value,
      difficulty: difficulty.value,
    })
    quizArtifactId.value = res.artifact_id
    quizTitle.value = String(res.content.source_label || topic.value)
    questions.value = (res.content.questions as GeneratedQuestion[]) || []
    store.pushToast(`Generated ${questions.value.length} quiz questions.`, 'success')
  } catch (err) {
    quizError.value = err instanceof Error ? err.message : 'Unable to generate quiz'
  } finally {
    generating.value = false
  }
}

async function handleSubmitQuiz(): Promise<void> {
  if (!store.token || !quizArtifactId.value) return
  submitting.value = true
  quizError.value = null
  try {
    evaluation.value = await submitQuizAnswers(store.token, quizArtifactId.value, answers.value)
    await store.loadLearningHistory()
    store.pushToast(`Score: ${evaluation.value.accuracy_pct}%`, 'success')
  } catch (err) {
    quizError.value = err instanceof Error ? err.message : 'Unable to submit quiz'
  } finally {
    submitting.value = false
  }
}

onMounted(() => {
  if (store.isAuthenticated && store.materials.length === 0) {
    void store.loadMaterials()
  }
})
</script>

<template>
  <div class="practice-page">
    <header class="page-head">
      <p class="eyebrow">Layer 3 · Amber Practice Studio</p>
      <h1>Practice</h1>
      <p class="lead">
        Select 1–3 analyzed PDFs to launch an instant quiz from their curated 50-question banks.
      </p>
    </header>

    <section v-if="store.isAuthenticated" class="card bank-card">
      <div class="bank-head">
        <div>
          <h2>Practice from Analyzed PDFs (Select 1–3)</h2>
          <p class="bank-sub">Questions are pre-curated when you click "Analyse Notes" in My Materials.</p>
        </div>
        <RouterLink to="/materials" class="btn btn--secondary btn--sm">Manage Materials</RouterLink>
      </div>

      <div v-if="analyzedMaterials.length === 0" class="empty-bank">
        No analyzed materials with question banks yet. Go to <strong>My Materials</strong> and click <strong>Analyse Notes</strong> on a PDF.
      </div>

      <div v-else class="bank-picker">
        <div class="material-chips">
          <button
            v-for="m in analyzedMaterials"
            :key="m.source_id"
            type="button"
            class="mat-chip"
            :class="{ 'mat-chip--selected': selectedSourceIds.includes(m.source_id) }"
            @click="toggleMaterial(m.source_id)"
          >
            <span>{{ m.original_filename }}</span>
            <span class="badge badge--ok">
              v{{ m.bank_version || 1 }} · {{ m.question_bank_count }} MCQs
            </span>
          </button>
        </div>

        <div class="bank-controls">
          <label class="count-label">
            <span>Session length:</span>
            <select v-model.number="bankCount" aria-label="Session length">
              <option :value="10">10 questions</option>
              <option :value="20">20 questions</option>
              <option :value="30">30 questions</option>
              <option :value="50">50 questions</option>
            </select>
          </label>
          <button
            type="button"
            class="btn btn--primary"
            :disabled="generating || selectedSourceIds.length === 0"
            @click="handleStartBankPractice"
          >
            {{ generating ? 'Loading Quiz...' : `Start Practice (${selectedSourceIds.length} PDF${selectedSourceIds.length === 1 ? '' : 's'})` }}
          </button>
        </div>
      </div>

      <details class="custom-details">
        <summary>Or generate a custom topic quiz</summary>
        <form class="quiz-gen-form" @submit.prevent="handleGenerateQuiz">
          <input
            v-model="topic"
            type="text"
            required
            placeholder="Topic (e.g. Concentration of Solutions)"
          />
          <select v-model="difficulty" aria-label="Difficulty">
            <option value="easy">Easy</option>
            <option value="medium">Medium</option>
            <option value="hard">Hard</option>
          </select>
          <select v-model.number="questionCount" aria-label="Question count">
            <option :value="3">3 questions</option>
            <option :value="5">5 questions</option>
            <option :value="10">10 questions</option>
          </select>
          <button type="submit" class="btn btn--secondary btn--sm" :disabled="generating">
            Generate
          </button>
        </form>
      </details>

      <p v-if="quizError" class="err-msg" role="alert">{{ quizError }}</p>
    </section>

    <section v-if="questions.length > 0" class="card quiz-card">
      <div class="quiz-card__meta">
        <span class="badge badge--accent">{{ questions.length }} Questions</span>
        <span class="quiz-topic">{{ quizTitle }}</span>
      </div>

      <div v-for="(q, qIdx) in questions" :key="q.question_id" class="q-block">
        <div class="q-head">
          <span class="badge">{{ q.question_id }}</span>
          <span v-if="q.difficulty" class="badge">{{ q.difficulty }}</span>
          <span v-if="q.concept" class="q-concept">{{ q.concept }}</span>
        </div>
        <h3 class="quiz-prompt">
          {{ qIdx + 1 }}. <RichMathText :text="q.prompt" />
        </h3>
        <div v-if="q.options && q.options.length > 0" class="options">
          <label
            v-for="opt in q.options"
            :key="opt"
            class="option"
            :class="{ 'option--selected': answers[q.question_id] === opt }"
          >
            <input
              v-model="answers[q.question_id]"
              type="radio"
              :name="`q-${q.question_id}`"
              :value="opt"
              :disabled="Boolean(evaluation)"
            />
            <RichMathText :text="opt" />
          </label>
        </div>
      </div>

      <div v-if="!evaluation" class="quiz-actions">
        <button type="button" class="btn btn--primary" :disabled="submitting" @click="handleSubmitQuiz">
          {{ submitting ? 'Grading...' : 'Submit Answers' }}
        </button>
      </div>

      <div v-else class="feedback" role="status">
        <strong>Score: {{ evaluation.total_score }} / {{ evaluation.max_score }} ({{ evaluation.accuracy_pct }}%)</strong>
        <ul class="eval-list">
          <li v-for="ev in evaluation.evaluations" :key="ev.question_id">
            <span class="badge" :class="ev.is_correct ? 'badge--ok' : 'badge--err'">
              {{ ev.is_correct ? 'Correct' : 'Incorrect' }}
            </span>
            <RichMathText :text="ev.feedback" />
          </li>
        </ul>
      </div>
    </section>

    <section v-if="!store.isAuthenticated || questions.length === 0" class="card quiz-card">
      <div class="quiz-card__meta">
        <span class="badge badge--accent">Illustrative Question</span>
        <span class="quiz-topic">Information Theory</span>
      </div>

      <h2 class="quiz-prompt">
        For a fair binary coin flip with <KatexFormula expression="P(H) = P(T) = 0.5" />, what is the Shannon entropy <KatexFormula expression="H(X)" />?
      </h2>

      <div class="options" role="radiogroup" aria-label="Answer choices">
        <label
          v-for="(opt, idx) in [
            '1 bit — both outcomes are equally likely',
            '0 bits — the outcome is completely certain',
            '2 bits — two possible states exist',
            '0.5 bits — half of the maximum entropy',
          ]"
          :key="opt"
          class="option"
          :class="{
            'option--selected': selectedSample === idx,
            'option--correct': sampleSubmitted && idx === 0,
            'option--wrong': sampleSubmitted && selectedSample === idx && idx !== 0,
          }"
        >
          <input
            v-model="selectedSample"
            type="radio"
            name="sample-option"
            :value="idx"
            :disabled="sampleSubmitted"
          />
          <span>{{ opt }}</span>
        </label>
      </div>

      <div class="quiz-actions">
        <button
          v-if="!sampleSubmitted"
          type="button"
          class="btn btn--primary"
          :disabled="selectedSample === null"
          @click="sampleSubmitted = true"
        >
          Check Understanding
        </button>
        <button
          v-else
          type="button"
          class="btn btn--secondary"
          @click="selectedSample = null; sampleSubmitted = false"
        >
          Try Again
        </button>
      </div>

      <div v-if="sampleSubmitted" class="feedback" role="status">
        <strong>{{ selectedSample === 0 ? 'Correct.' : 'Not quite.' }}</strong>
        <p>
          Substituting into the definition yields
          <KatexFormula expression="H(X) = -\left(0.5\log_2 0.5 + 0.5\log_2 0.5\right) = 1\text{ bit}" />.
        </p>
      </div>
    </section>
  </div>
</template>

<style scoped>
.practice-page {
  display: flex;
  flex-direction: column;
  gap: var(--space-6);
  max-width: 860px;
}

.eyebrow {
  margin: 0 0 0.25rem;
  font-size: var(--text-xs);
  font-weight: 600;
  color: var(--color-warning);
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

.bank-head {
  display: flex;
  align-items: flex-start;
  justify-content: space-between;
  flex-wrap: wrap;
  gap: var(--space-3);
  margin-bottom: var(--space-4);
}

.bank-head h2 {
  margin: 0 0 0.2rem;
  font-size: var(--text-lg);
}

.bank-sub {
  margin: 0;
  font-size: var(--text-xs);
  color: var(--color-text-muted);
}

.empty-bank {
  padding: var(--space-4);
  border-radius: var(--radius-sm);
  background: var(--color-surface-subtle);
  border: 1px dashed var(--color-border-strong);
  font-size: var(--text-sm);
}

.material-chips {
  display: flex;
  flex-wrap: wrap;
  gap: var(--space-2);
  margin-bottom: var(--space-4);
}

.mat-chip {
  display: inline-flex;
  align-items: center;
  gap: var(--space-2);
  min-height: 44px;
  padding: 0.45rem 0.9rem;
  border-radius: var(--radius-pill);
  border: 1px solid var(--color-border-strong);
  background: var(--color-surface-subtle);
  cursor: pointer;
  font-size: var(--text-sm);
  font-weight: 600;
}

.mat-chip--selected {
  border-color: var(--color-primary);
  background: var(--color-primary-soft);
}

.bank-controls {
  display: flex;
  align-items: center;
  flex-wrap: wrap;
  gap: var(--space-4);
}

.count-label {
  display: inline-flex;
  align-items: center;
  gap: var(--space-2);
  font-size: var(--text-sm);
}

.count-label select,
.quiz-gen-form input,
.quiz-gen-form select {
  min-height: 38px;
  padding: 0.4rem 0.75rem;
  border-radius: var(--radius-sm);
  border: 1px solid var(--color-border-strong);
  background: var(--color-surface);
  font-size: var(--text-sm);
}

.custom-details {
  margin-top: var(--space-4);
  padding-top: var(--space-3);
  border-top: 1px solid var(--color-border);
  font-size: var(--text-xs);
  color: var(--color-text-muted);
}

.custom-details summary {
  cursor: pointer;
  font-weight: 600;
}

.quiz-gen-form {
  display: flex;
  flex-wrap: wrap;
  gap: var(--space-3);
  margin-top: var(--space-3);
}

.quiz-gen-form input {
  flex: 1;
  min-width: 220px;
}

.err-msg {
  margin: var(--space-2) 0 0;
  color: var(--color-error);
  font-size: var(--text-sm);
}

.quiz-card__meta {
  display: flex;
  align-items: center;
  justify-content: space-between;
  margin-bottom: var(--space-4);
}

.quiz-topic {
  font-size: var(--text-xs);
  color: var(--color-text-subtle);
}

.q-block {
  margin-bottom: var(--space-6);
  padding-bottom: var(--space-4);
  border-bottom: 1px solid var(--color-border);
}

.q-head {
  display: flex;
  align-items: center;
  gap: var(--space-2);
  margin-bottom: var(--space-2);
}

.q-concept {
  font-size: var(--text-xs);
  color: var(--color-text-subtle);
}

.quiz-prompt {
  margin: 0 0 var(--space-3);
  font-size: var(--text-base);
  line-height: 1.5;
}

.options {
  display: flex;
  flex-direction: column;
  gap: var(--space-2);
}

.option {
  display: flex;
  align-items: center;
  gap: var(--space-3);
  min-height: 44px;
  padding: var(--space-3) var(--space-4);
  border: 1px solid var(--color-border);
  border-radius: var(--radius-sm);
  cursor: pointer;
  font-size: var(--text-sm);
}

.option--selected {
  border-color: var(--color-primary);
  background: var(--color-primary-soft);
}

.option--correct {
  border-color: var(--color-success);
  background: var(--color-success-soft);
}

.option--wrong {
  border-color: var(--color-error);
  background: var(--color-error-soft);
}

.feedback {
  margin-top: var(--space-4);
  padding: var(--space-4);
  border-radius: var(--radius-sm);
  background: var(--color-surface-subtle);
  border: 1px solid var(--color-border);
  font-size: var(--text-sm);
}

.eval-list {
  margin: var(--space-3) 0 0;
  padding: 0;
  list-style: none;
  display: flex;
  flex-direction: column;
  gap: var(--space-2);
}

.eval-list li {
  display: flex;
  align-items: center;
  gap: var(--space-2);
}
</style>
