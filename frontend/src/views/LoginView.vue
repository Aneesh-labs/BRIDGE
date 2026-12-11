<script setup lang="ts">
import { ref } from 'vue'
import { useRouter } from 'vue-router'
import { useAppStore } from '@/stores/app'

const router = useRouter()
const store = useAppStore()

const email = ref('')
const password = ref('')

async function handleSubmit(): Promise<void> {
  const ok = await store.login(email.value.trim(), password.value)
  if (ok) {
    await router.push('/')
  }
}
</script>

<template>
  <div class="auth-wrap">
    <section class="card auth-card">
      <p class="eyebrow">BRIDGE Account</p>
      <h1>Sign in</h1>
      <p class="lead">Access your materials, knowledge library, and learning sessions.</p>

      <form class="form" @submit.prevent="handleSubmit">
        <div class="field">
          <label for="login-email">Email</label>
          <input
            id="login-email"
            v-model="email"
            type="email"
            required
            autocomplete="email"
            placeholder="you@example.com"
          />
        </div>

        <div class="field">
          <label for="login-password">Password</label>
          <input
            id="login-password"
            v-model="password"
            type="password"
            required
            autocomplete="current-password"
            placeholder="Enter your password"
          />
        </div>

        <p v-if="store.authError" class="form-err" role="alert">{{ store.authError }}</p>

        <button type="submit" class="btn btn--primary" :disabled="store.authLoading">
          {{ store.authLoading ? 'Signing in...' : 'Sign in' }}
        </button>
      </form>

      <p class="auth-foot">
        New to BRIDGE? <RouterLink to="/register">Create an account</RouterLink>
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
