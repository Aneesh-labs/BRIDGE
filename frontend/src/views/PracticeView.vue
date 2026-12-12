<script setup lang="ts">
import { onMounted, ref } from 'vue'
import { useRoute } from 'vue-router'
import KatexFormula from '@/components/KatexFormula.vue'
import { generateQuiz, submitQuizAnswers, type QuizSubmitResponse } from '@/services/api'
import { useAppStore } from '@/stores/app'

interface GeneratedQuestion {
  question_id: string
  question_type: string
  prompt: string
  options: string[]
}

const route = useRoute()
const store = useAppStore()
const topic = ref(typeof route.query.topic === 'string' ? route.query.topic : '')

onMounted(() => {
  if (!topic.value && typeof route.query.topic === 'string') {
    topic.value = route.query.topic
  }
})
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
    quizTitle.value = String(res.content.title || topic.value)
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
</script>

<template>
  <div class="practice-page">
    <header class="page-head">
      <p class="eyebrow">Layer 3 · Conceptual Practice</p>
      <h1>Practice</h1>
      <p class="lead">
        Generate targeted quizzes grounded in your uploaded materials and receive deterministic grading feedback.
      </p>
    </header>

    <section v-if="store.isAuthenticated" class="card">
      <h2>Generate a Quiz from Your Materials</h2>
      <form class="quiz-gen-form" @submit.prevent="handleGenerateQuiz">
        <input
          v-model="topic"
          type="text"
          required
          placeholder="Topic (e.g. Newton's Laws of Motion)"
        />
        <select v-model="difficulty" aria-label="Difficulty">
          <option value="easy">Easy</option>
          <option value="medium">Medium</option>
          <option value="hard">Hard</option>
        </select>
        <select v-model.number="questionCount" aria-label="Question count">
          <option :value="2">2 questions</option>
          <option :value="3">3 questions</option>
          <option :value="5">5 questions</option>
        </select>
        <button type="submit" class="btn btn--primary btn--sm" :disabled="generating">
          {{ generating ? 'Generating...' : 'Generate Quiz' }}
        </button>
      </form>
      <p v-if="quizError" class="err-msg" role="alert">{{ quizError }}</p>
    </section>

    <section v-if="questions.length > 0" class="card quiz-card">
      <div class="quiz-card__meta">
        <span class="badge badge--ok">Live BLOL Quiz</span>
        <span class="quiz-topic">{{ quizTitle }}</span>
      </div>

      <div v-for="(q, qIdx) in questions" :key="q.question_id" class="q-block">
        <h3 class="quiz-prompt">{{ qIdx + 1 }}. {{ q.prompt }}</h3>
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
            <span>{{ opt }}</span>
          </label>
        </div>
        <input
          v-else
          v-model="answers[q.question_id]"
          type="text"
          class="short-input"
          placeholder="Your answer..."
          :disabled="Boolean(evaluation)"
        />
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
            <span>{{ ev.feedback }}</span>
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
  max-width: 820px;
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

.quiz-gen-form {
  display: flex;
  flex-wrap: wrap;
  gap: var(--space-3);
  margin-top: var(--space-3);
}

.quiz-gen-form input,
.quiz-gen-form select,
.short-input {
  padding: 0.55rem 0.85rem;
  border-radius: var(--radius-sm);
  border: 1px solid var(--color-border-strong);
  font-size: var(--text-sm);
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
  margin-bottom: var(--space-3);
}

.quiz-topic {
  font-size: var(--text-xs);
  color: var(--color-text-subtle);
}

.q-block {
  margin-bottom: var(--space-5);
}

.quiz-prompt {
  margin: 0 0 var(--space-3);
  font-size: var(--text-base);
  line-height: 1.45;
}

.options {
  display: flex;
  flex-direction: column;
  gap: var(--space-2);
  margin-bottom: var(--space-4);
}

.option {
  display: flex;
  align-items: center;
  gap: var(--space-3);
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
