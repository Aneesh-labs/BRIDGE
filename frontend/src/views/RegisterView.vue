<script setup lang="ts">
import { ref } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { useAppStore } from '@/stores/app'

const route = useRoute()
const router = useRouter()
const store = useAppStore()

const displayName = ref('')
const email = ref('')
const password = ref('')
const localError = ref<string | null>(null)

async function handleSubmit(): Promise<void> {
  localError.value = null
  const trimmedName = displayName.value.trim()
  const trimmedEmail = email.value.trim()

  if (!trimmedName) {
    localError.value = 'Display name is required.'
    return
  }
  if (!trimmedEmail || !trimmedEmail.includes('@')) {
    localError.value = 'Please enter a valid email address.'
    return
  }
  if (password.value.length < 8) {
    localError.value = 'Password must be at least 8 characters.'
    return
  }

  const ok = await store.register(trimmedEmail, trimmedName, password.value)
  if (ok) {
    const redirect = typeof route.query.redirect === 'string' ? route.query.redirect : '/'
    await router.push(redirect)
  }
}
</script>

<template>
  <div class="auth-wrap">
    <section class="card auth-card">
      <p class="eyebrow">Get Started</p>
      <h1>Create your account</h1>
      <p class="lead">Build your personal knowledge workspace on BRIDGE.</p>

      <form class="form" novalidate @submit.prevent="handleSubmit">
        <div class="field">
          <label for="reg-name">Display Name</label>
          <input
            id="reg-name"
            v-model="displayName"
            type="text"
            required
            autocomplete="name"
            placeholder="Your name"
          />
          <span v-if="store.authFieldErrors.display_name" class="field-err">
            {{ store.authFieldErrors.display_name }}
          </span>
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
          <span v-if="store.authFieldErrors.email" class="field-err">
            {{ store.authFieldErrors.email }}
          </span>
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
          <span v-if="store.authFieldErrors.password" class="field-err">
            {{ store.authFieldErrors.password }}
          </span>
        </div>

        <p v-if="localError || store.authError" class="form-err" role="alert">
          {{ localError || store.authError }}
        </p>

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

.field-err,
.form-err {
  margin: 0;
  color: var(--color-error);
  font-size: var(--text-xs);
}

.form-err {
  font-size: var(--text-sm);
}

.auth-foot {
  margin: var(--space-5) 0 0;
  font-size: var(--text-sm);
  color: var(--color-text-muted);
}
</style>
