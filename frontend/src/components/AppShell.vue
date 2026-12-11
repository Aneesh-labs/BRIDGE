<script setup lang="ts">
import { useRoute } from 'vue-router'

const route = useRoute()

const navItems = [
  { to: '/', label: 'Dashboard' },
  { to: '/materials', label: 'Materials' },
  { to: '/library', label: 'Library' },
  { to: '/practice', label: 'Practice' },
  { to: '/revision', label: 'Revision' },
  { to: '/settings', label: 'Settings' },
]
</script>

<template>
  <div class="shell">
    <aside class="sidebar" aria-label="Primary Navigation">
      <div class="brand">
        <span class="brand__mark">B</span>
        <span class="brand__name">BRIDGE</span>
      </div>
      <nav class="nav">
        <RouterLink
          v-for="item in navItems"
          :key="item.to"
          :to="item.to"
          class="nav__link"
          :class="{ 'nav__link--active': route.path === item.to }"
        >
          {{ item.label }}
        </RouterLink>
      </nav>
      <div class="sidebar__footer">
        <RouterLink to="/login" class="nav__link">Sign in</RouterLink>
        <RouterLink to="/register" class="nav__link">Register</RouterLink>
      </div>
    </aside>

    <main class="content">
      <slot />
    </main>
  </div>
</template>

<style scoped>
.shell {
  display: flex;
  min-height: 100vh;
}

.sidebar {
  width: var(--sidebar-width);
  background: var(--color-surface);
  border-right: 1px solid var(--color-border);
  display: flex;
  flex-direction: column;
  padding: var(--space-6) var(--space-4);
  gap: var(--space-6);
}

.brand {
  display: flex;
  align-items: center;
  gap: var(--space-3);
  font-weight: 700;
  font-size: var(--text-lg);
  color: var(--color-text);
}

.brand__mark {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  width: 30px;
  height: 30px;
  border-radius: var(--radius-sm);
  background: var(--color-primary);
  color: #ffffff;
  font-size: var(--text-sm);
}

.nav {
  display: flex;
  flex-direction: column;
  gap: var(--space-1);
  flex: 1;
}

.nav__link {
  display: block;
  padding: var(--space-2) var(--space-3);
  border-radius: var(--radius-sm);
  color: var(--color-text-muted);
  font-size: var(--text-sm);
  font-weight: 500;
}

.nav__link:hover {
  background: var(--color-surface-muted);
  color: var(--color-text);
}

.nav__link--active {
  background: var(--color-surface-muted);
  color: var(--color-primary);
  font-weight: 600;
}

.sidebar__footer {
  border-top: 1px solid var(--color-border);
  padding-top: var(--space-4);
  display: flex;
  flex-direction: column;
  gap: var(--space-1);
}

.content {
  flex: 1;
  padding: var(--space-8);
  max-width: 1120px;
}

@media (max-width: 768px) {
  .shell {
    flex-direction: column;
  }

  .sidebar {
    width: 100%;
    border-right: none;
    border-bottom: 1px solid var(--color-border);
    padding: var(--space-4);
  }

  .nav {
    flex-direction: row;
    flex-wrap: wrap;
  }

  .content {
    padding: var(--space-4);
  }
}
</style>
