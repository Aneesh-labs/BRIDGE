<script setup lang="ts">
import { ref } from 'vue'
import { useRouter } from 'vue-router'
import { useAppStore } from '@/stores/app'

const router = useRouter()
const store = useAppStore()

const displayName = ref('')
const email = ref('')
const password = ref('')

async function handleSubmit(): Promise<void> {
  const ok = await store.register(email.value.trim(), displayName.value.trim(), password.value)
  if (ok) {
    await router.push('/')
  }
}
</script>

<template>
  <div class="auth-wrap">
    <section class="card auth-card">
      <p class="eyebrow">Get Started</p>
      <h1>Create your account</h1>
      <p class="lead">Build your personal knowledge workspace on BRIDGE.</p>

      <form class="form" @submit.prevent="handleSubmit">
        <div class="field">
          <label for="reg-name">Display Name</label>
          <input
            id="reg-name"
            v-model="displayName"
            type="text"
            required
            minlength="2"
            autocomplete="name"
            placeholder="Your name"
          />
        </div>

        <div class="field">
          <label for="reg-email">Email</label>
          <input
            id="reg-email"
            v-model="email"
            type="email"
            required
            autocomplete="email"
            placeholder="you@example.com"
          />
        </div>

        <div class="field">
          <label for="reg-password">Password</label>
          <input
            id="reg-password"
            v-model="password"
            type="password"
            required
            minlength="8"
            autocomplete="new-password"
            placeholder="At least 8 characters"
          />
        </div>

        <p v-if="store.authError" class="form-err" role="alert">{{ store.authError }}</p>

        <button type="submit" class="btn btn--primary" :disabled="store.authLoading">
          {{ store.authLoading ? 'Creating account...' : 'Create Account' }}
        </button>
      </form>

      <p class="auth-foot">
        Already have an account? <RouterLink to="/login">Sign in</RouterLink>
      </p>
    </section>
  </div>
</template>

<style scoped>
.auth-wrap {
  display: flex;
  justify-content: center;
  padding: var(--space-6) 0;
}

.auth-card {
  max-width: 440px;
  width: 100%;
}

.eyebrow {
  margin: 0 0 0.25rem;
  font-size: var(--text-xs);
  font-weight: 600;
  color: var(--color-primary);
  text-transform: uppercase;
  letter-spacing: 0.05em;
}

.auth-card h1 {
  margin: 0 0 0.25rem;
  font-size: var(--text-2xl);
}

.lead {
  margin: 0 0 var(--space-5);
  font-size: var(--text-sm);
  color: var(--color-text-muted);
}

.form {
  display: flex;
  flex-direction: column;
  gap: var(--space-4);
}

.field {
  display: flex;
  flex-direction: column;
  gap: 0.35rem;
}

.field label {
  font-size: var(--text-sm);
  font-weight: 600;
}

.field input {
  padding: 0.6rem 0.85rem;
  border-radius: var(--radius-sm);
  border: 1px solid var(--color-border-strong);
  font-size: var(--text-sm);
}

.form-err {
  margin: 0;
  color: var(--color-error);
  font-size: var(--text-sm);
}

.auth-foot {
  margin: var(--space-5) 0 0;
  font-size: var(--text-sm);
  color: var(--color-text-muted);
}
</style>
