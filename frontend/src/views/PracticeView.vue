<script setup lang="ts">
import { ref } from 'vue'
import KatexFormula from '@/components/KatexFormula.vue'

const selectedOption = ref<number | null>(null)
const submitted = ref(false)

const options = [
  '1 bit — both outcomes are equally likely',
  '0 bits — the outcome is completely certain',
  '2 bits — two possible states exist',
  '0.5 bits — half of the maximum entropy',
]

const correctIndex = 0

function submitAnswer(): void {
  if (selectedOption.value !== null) {
    submitted.value = true
  }
}

function resetQuestion(): void {
  selectedOption.value = null
  submitted.value = false
}
</script>

<template>
  <div class="practice-page">
    <header class="page-head">
      <p class="eyebrow">Layer 3 · Conceptual Practice</p>
      <h1>Practice</h1>
      <p class="lead">
        Interactive conceptual checks with step-by-step derivations. Live BLOL quiz generation connects in Stage 5.3.
      </p>
    </header>

    <section class="card quiz-card">
      <div class="quiz-card__meta">
        <span class="badge badge--accent">Illustrative Question</span>
        <span class="quiz-topic">Information Theory</span>
      </div>

      <h2 class="quiz-prompt">
        For a fair binary coin flip with <KatexFormula expression="P(H) = P(T) = 0.5" />, what is the Shannon entropy <KatexFormula expression="H(X)" />?
      </h2>

      <div class="options" role="radiogroup" aria-label="Answer choices">
        <label
          v-for="(opt, idx) in options"
          :key="opt"
          class="option"
          :class="{
            'option--selected': selectedOption === idx,
            'option--correct': submitted && idx === correctIndex,
            'option--wrong': submitted && selectedOption === idx && idx !== correctIndex,
          }"
        >
          <input
            v-model="selectedOption"
            type="radio"
            name="quiz-option"
            :value="idx"
            :disabled="submitted"
          />
          <span>{{ opt }}</span>
        </label>
      </div>

      <div class="quiz-actions">
        <button
          v-if="!submitted"
          type="button"
          class="btn btn--primary"
          :disabled="selectedOption === null"
          @click="submitAnswer"
        >
          Check Understanding
        </button>
        <button v-else type="button" class="btn btn--secondary" @click="resetQuestion">
          Try Again
        </button>
      </div>

      <div v-if="submitted" class="feedback" role="status">
        <strong>{{ selectedOption === correctIndex ? 'Correct.' : 'Not quite.' }}</strong>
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

.quiz-prompt {
  margin: 0 0 var(--space-4);
  font-size: var(--text-lg);
  line-height: 1.45;
}

.options {
  display: flex;
  flex-direction: column;
  gap: var(--space-2);
  margin-bottom: var(--space-5);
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

.feedback p {
  margin: var(--space-2) 0 0;
}
</style>
