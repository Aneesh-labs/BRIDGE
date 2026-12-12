<script setup lang="ts">
import { computed, onMounted, ref } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import ToastContainer from '@/components/ToastContainer.vue'
import { useAppStore } from '@/stores/app'

const route = useRoute()
const router = useRouter()
const store = useAppStore()

const sidebarCollapsed = ref(false)
const mobileMenuOpen = ref(false)
const helpOpen = ref(false)
const notificationsOpen = ref(false)

const mainNav = [
  { to: '/', label: 'Home', icon: 'home', accent: 'primary' },
  { to: '/materials', label: 'My Materials', icon: 'upload', accent: 'primary' },
  { to: '/library', label: 'Knowledge Library', icon: 'book', accent: 'teal' },
  { to: '/explore', label: 'Explore Concepts', icon: 'compass', accent: 'violet' },
  { to: '/practice', label: 'Practice', icon: 'check', accent: 'amber' },
  { to: '/revision', label: 'Recent Sections', icon: 'clock', accent: 'cyan' },
]

const mobileBottomNav = mainNav.slice(0, 5)

const todayFormatted = computed(() =>
  new Intl.DateTimeFormat('en-US', {
    weekday: 'short',
    month: 'short',
    day: 'numeric',
  }).format(new Date()),
)

const userInitials = computed(() => {
  const name = store.user?.display_name?.trim()
  if (!name) return 'G'
  return name
    .split(/\s+/)
    .slice(0, 2)
    .map((p) => p[0]?.toUpperCase() ?? '')
    .join('')
})

onMounted(() => {
  store.applyTheme()
  void store.checkBackendHealth()
  if (store.token && !store.user) {
    void store.initSession()
  }
})

function closeMobileMenu(): void {
  mobileMenuOpen.value = false
}

function handleSearchSubmit(): void {
  if (route.path !== '/library' && route.path !== '/explore') {
    void router.push('/library')
  }
}
</script>

<template>
  <div class="workspace" :class="{ 'workspace--collapsed': sidebarCollapsed }">
    <div
      v-if="mobileMenuOpen"
      class="backdrop"
      aria-hidden="true"
      @click="closeMobileMenu"
    />

    <aside
      class="sidebar"
      :class="{ 'sidebar--open': mobileMenuOpen, 'sidebar--collapsed': sidebarCollapsed }"
      aria-label="Primary Navigation"
    >
      <div class="sidebar__top">
        <RouterLink to="/" class="brand" @click="closeMobileMenu">
          <span class="brand__mark" aria-hidden="true">
            <svg width="18" height="18" viewBox="0 0 24 24" fill="none">
              <path
                d="M4 17V7M20 17V7M4 12C7.5 8 16.5 8 20 12M8 17V10.5M16 17V10.5"
                stroke="currentColor"
                stroke-width="2.2"
                stroke-linecap="round"
              />
            </svg>
          </span>
          <span v-if="!sidebarCollapsed" class="brand__text">
            <span class="brand__name">BRIDGE</span>
            <span class="brand__sub">Adaptive Workspace</span>
          </span>
        </RouterLink>

        <button
          type="button"
          class="collapse-btn"
          :aria-label="sidebarCollapsed ? 'Expand sidebar' : 'Collapse sidebar'"
          :aria-expanded="!sidebarCollapsed"
          @click="sidebarCollapsed = !sidebarCollapsed"
        >
          <svg width="16" height="16" viewBox="0 0 24 24" fill="none">
            <path
              :d="sidebarCollapsed ? 'M9 6l6 6-6 6' : 'M15 6l-6 6 6 6'"
              stroke="currentColor"
              stroke-width="2"
              stroke-linecap="round"
              stroke-linejoin="round"
            />
          </svg>
        </button>
      </div>

      <nav class="nav" aria-label="Main workspace sections">
        <RouterLink
          v-for="item in mainNav"
          :key="item.to"
          :to="item.to"
          class="nav__link"
          :class="[
            { 'nav__link--active': route.path === item.to },
            `nav__link--${item.accent}`,
          ]"
          :title="sidebarCollapsed ? item.label : undefined"
          @click="closeMobileMenu"
        >
          <span class="nav__icon" aria-hidden="true">
            <svg v-if="item.icon === 'home'" width="18" height="18" viewBox="0 0 24 24" fill="none">
              <path
                d="M3 10.5L12 3l9 7.5V20a1 1 0 0 1-1 1h-5.5v-6h-5v6H4a1 1 0 0 1-1-1v-9.5z"
                stroke="currentColor"
                stroke-width="1.8"
                stroke-linejoin="round"
              />
            </svg>
            <svg v-else-if="item.icon === 'upload'" width="18" height="18" viewBox="0 0 24 24" fill="none">
              <path
                d="M14 3H7a2 2 0 0 0-2 2v14a2 2 0 0 0 2 2h10a2 2 0 0 0 2-2V8l-5-5z"
                stroke="currentColor"
                stroke-width="1.8"
                stroke-linejoin="round"
              />
              <path d="M14 3v5h5M12 17v-5M9.5 14.5L12 12l2.5 2.5" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" />
            </svg>
            <svg v-else-if="item.icon === 'book'" width="18" height="18" viewBox="0 0 24 24" fill="none">
              <path
                d="M4 5.5A2.5 2.5 0 0 1 6.5 3H20v17H6.5A2.5 2.5 0 0 0 4 22V5.5z"
                stroke="currentColor"
                stroke-width="1.8"
                stroke-linejoin="round"
              />
              <path d="M4 18.5A2.5 2.5 0 0 1 6.5 16H20" stroke="currentColor" stroke-width="1.8" />
            </svg>
            <svg v-else-if="item.icon === 'compass'" width="18" height="18" viewBox="0 0 24 24" fill="none">
              <circle cx="12" cy="12" r="9" stroke="currentColor" stroke-width="1.8" />
              <path d="M15.5 8.5l-2.2 5.2-5.2 2.2 2.2-5.2 5.2-2.2z" stroke="currentColor" stroke-width="1.8" stroke-linejoin="round" />
            </svg>
            <svg v-else-if="item.icon === 'check'" width="18" height="18" viewBox="0 0 24 24" fill="none">
              <rect x="4" y="4" width="16" height="16" rx="3" stroke="currentColor" stroke-width="1.8" />
              <path d="M8.5 12.5l2.3 2.3 4.7-5.1" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" />
            </svg>
            <svg v-else width="18" height="18" viewBox="0 0 24 24" fill="none">
              <circle cx="12" cy="12" r="9" stroke="currentColor" stroke-width="1.8" />
              <path d="M12 7.5V12l3 2" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" />
            </svg>
          </span>
          <span v-if="!sidebarCollapsed" class="nav__label">{{ item.label }}</span>
        </RouterLink>

        <div class="nav__divider" />

        <RouterLink
          to="/settings"
          class="nav__link"
          :class="{ 'nav__link--active': route.path === '/settings' }"
          :title="sidebarCollapsed ? 'Settings' : undefined"
          @click="closeMobileMenu"
        >
          <span class="nav__icon" aria-hidden="true">
            <svg width="18" height="18" viewBox="0 0 24 24" fill="none">
              <circle cx="12" cy="12" r="3" stroke="currentColor" stroke-width="1.8" />
              <path
                d="M19.4 15a1.6 1.6 0 0 0 .33 1.82l.06.06a2 2 0 1 1-2.83 2.83l-.06-.06a1.6 1.6 0 0 0-1.82-.33 1.6 1.6 0 0 0-1 1.51V21a2 2 0 1 1-4 0v-.09a1.6 1.6 0 0 0-1-1.51 1.6 1.6 0 0 0-1.82.33l-.06.06a2 2 0 1 1-2.83-2.83l.06-.06a1.6 1.6 0 0 0 .33-1.82 1.6 1.6 0 0 0-1.51-1H3a2 2 0 1 1 0-4h.09a1.6 1.6 0 0 0 1.51-1 1.6 1.6 0 0 0-.33-1.82l-.06-.06a2 2 0 1 1 2.83-2.83l.06.06a1.6 1.6 0 0 0 1.82.33H9a1.6 1.6 0 0 0 1-1.51V3a2 2 0 1 1 4 0v.09a1.6 1.6 0 0 0 1 1.51 1.6 1.6 0 0 0 1.82-.33l.06-.06a2 2 0 1 1 2.83 2.83l-.06.06a1.6 1.6 0 0 0-.33 1.82V9c.26.6.85 1 1.51 1H21a2 2 0 1 1 0 4h-.09a1.6 1.6 0 0 0-1.51 1z"
                stroke="currentColor"
                stroke-width="1.6"
              />
            </svg>
          </span>
          <span v-if="!sidebarCollapsed" class="nav__label">Settings</span>
        </RouterLink>

        <button
          type="button"
          class="nav__link nav__button"
          :title="sidebarCollapsed ? 'Help' : undefined"
          @click="helpOpen = true; closeMobileMenu()"
        >
          <span class="nav__icon" aria-hidden="true">
            <svg width="18" height="18" viewBox="0 0 24 24" fill="none">
              <circle cx="12" cy="12" r="9" stroke="currentColor" stroke-width="1.8" />
              <path d="M9.6 9.5a2.4 2.4 0 0 1 4.6.8c0 1.6-2.2 2-2.2 3.2" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" />
              <circle cx="12" cy="17" r="1" fill="currentColor" />
            </svg>
          </span>
          <span v-if="!sidebarCollapsed" class="nav__label">Help</span>
        </button>
      </nav>

      <div v-if="!sidebarCollapsed" class="sidebar-callout">
        <div class="sidebar-callout__art" aria-hidden="true">
          <svg width="68" height="44" viewBox="0 0 88 56" fill="none">
            <rect x="10" y="18" width="44" height="30" rx="5" fill="#ffffff" stroke="#143B34" stroke-width="2" />
            <path d="M18 27h24M18 33h18M18 39h12" stroke="#1E6B5E" stroke-width="2" stroke-linecap="round" />
            <circle cx="64" cy="22" r="13" fill="#1E6B5E" stroke="#143B34" stroke-width="2" />
            <path d="M64 16v12M58 22l6-6 6 6" stroke="#ffffff" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" />
          </svg>
        </div>
        <p class="sidebar-callout__title">Reconstruct a new source</p>
        <p class="sidebar-callout__desc">Turn PDFs, notes, or images into ULR concepts.</p>
        <RouterLink to="/materials" class="sidebar-callout__cta" @click="closeMobileMenu">
          <span>Upload Material</span>
          <span aria-hidden="true">↗</span>
        </RouterLink>
      </div>
    </aside>

    <div class="main-column">
      <header class="topbar">
        <div class="topbar__left">
          <button
            type="button"
            class="mobile-toggle"
            aria-label="Open navigation menu"
            :aria-expanded="mobileMenuOpen"
            @click="mobileMenuOpen = !mobileMenuOpen"
          >
            <svg width="20" height="20" viewBox="0 0 24 24" fill="none">
              <path d="M4 7h16M4 12h16M4 17h16" stroke="currentColor" stroke-width="2" stroke-linecap="round" />
            </svg>
          </button>

          <form class="search-box" role="search" @submit.prevent="handleSearchSubmit">
            <svg class="search-box__icon" width="16" height="16" viewBox="0 0 24 24" fill="none" aria-hidden="true">
              <circle cx="11" cy="11" r="7" stroke="currentColor" stroke-width="2" />
              <path d="M20 20l-3.5-3.5" stroke="currentColor" stroke-width="2" stroke-linecap="round" />
            </svg>
            <label for="workspace-search" class="sr-only">Search concepts, materials, or sessions</label>
            <input
              id="workspace-search"
              v-model="store.searchQuery"
              type="search"
              placeholder="Search concepts, materials, or equations..."
              class="search-box__input"
            />
          </form>
        </div>

        <div class="topbar__right">
          <span class="date-pill">{{ todayFormatted }}</span>

          <span
            class="status-pill"
            :class="store.health ? 'status-pill--ok' : store.healthError ? 'status-pill--err' : ''"
            :title="store.health ? `Connected to ${store.health.app_name}` : store.healthError || 'Checking backend'"
          >
            <span class="status-pill__dot" />
            <span class="status-pill__text">{{ store.health ? 'API Online' : store.loadingHealth ? 'Checking' : 'Offline' }}</span>
          </span>

          <button
            type="button"
            class="icon-btn"
            :aria-label="store.theme === 'light' ? 'Switch to dark learning theme' : 'Switch to light learning theme'"
            :title="store.theme === 'light' ? 'Dark theme' : 'Light theme'"
            @click="store.toggleTheme()"
          >
            <svg v-if="store.theme === 'light'" width="18" height="18" viewBox="0 0 24 24" fill="none">
              <path d="M21 12.8A9 9 0 1 1 11.2 3a7 7 0 0 0 9.8 9.8z" stroke="currentColor" stroke-width="1.8" stroke-linejoin="round" />
            </svg>
            <svg v-else width="18" height="18" viewBox="0 0 24 24" fill="none">
              <circle cx="12" cy="12" r="4" stroke="currentColor" stroke-width="1.8" />
              <path d="M12 2v2M12 20v2M4.9 4.9l1.4 1.4M17.7 17.7l1.4 1.4M2 12h2M20 12h2M4.9 19.1l1.4-1.4M17.7 6.3l1.4-1.4" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" />
            </svg>
          </button>

          <div v-if="store.isAuthenticated" class="notif-wrap">
            <button
              type="button"
              class="icon-btn"
              aria-label="Workspace activity"
              :aria-expanded="notificationsOpen"
              @click="notificationsOpen = !notificationsOpen"
            >
              <svg width="18" height="18" viewBox="0 0 24 24" fill="none">
                <path
                  d="M15 17H5l1.4-1.4A2 2 0 0 0 7 14.2V11a5 5 0 0 1 10 0v3.2a2 2 0 0 0 .6 1.4L19 17h-4zM10 20a2 2 0 0 0 4 0"
                  stroke="currentColor"
                  stroke-width="1.8"
                  stroke-linecap="round"
                  stroke-linejoin="round"
                />
              </svg>
            </button>

            <div v-if="notificationsOpen" class="popover" role="dialog" aria-label="Recent material activity">
              <p class="popover__title">Recent Material Activity</p>
              <p v-if="store.materials.length === 0" class="popover__empty">
                No uploaded materials yet.
              </p>
              <ul v-else class="popover__list">
                <li v-for="m in store.materials.slice(0, 3)" :key="m.source_id">
                  <strong>{{ m.original_filename }}</strong> — {{ m.processing_status }}
                </li>
              </ul>
            </div>
          </div>

          <div v-if="store.isAuthenticated" class="profile-chip">
            <span class="profile-chip__avatar">{{ userInitials }}</span>
            <span class="profile-chip__name">{{ store.user?.display_name || 'Learner' }}</span>
            <button type="button" class="profile-chip__out" @click="store.logout()">Sign out</button>
          </div>
          <div v-else class="auth-links">
            <RouterLink to="/login" class="btn btn--secondary btn--sm">Sign in</RouterLink>
            <RouterLink to="/register" class="btn btn--primary btn--sm">Register</RouterLink>
          </div>
        </div>
      </header>

      <main class="content">
        <slot />
      </main>
    </div>

    <!-- Purpose-designed Mobile Bottom Navigation -->
    <nav class="mobile-bottom-nav" aria-label="Mobile quick navigation">
      <RouterLink
        v-for="item in mobileBottomNav"
        :key="item.to"
        :to="item.to"
        class="mobile-tab"
        :class="{ 'mobile-tab--active': route.path === item.to }"
      >
        <span class="mobile-tab__label">{{ item.label.replace('My ', '').replace('Knowledge ', '').replace(' Concepts', '') }}</span>
      </RouterLink>
    </nav>

    <div
      v-if="helpOpen"
      class="modal-backdrop"
      role="dialog"
      aria-modal="true"
      aria-labelledby="help-modal-title"
      @click.self="helpOpen = false"
    >
      <div class="modal card">
        <div class="modal__header">
          <h2 id="help-modal-title">How BRIDGE Works</h2>
          <button type="button" class="btn btn--secondary btn--sm" @click="helpOpen = false">Close</button>
        </div>
        <p class="modal__lead">Your knowledge. Reconstructed for understanding.</p>
        <ol class="modal__steps">
          <li><strong>Original Material Layer:</strong> Upload PDF, DOCX, TXT, Markdown, or image notes safely.</li>
          <li><strong>Universal Learning Representation (ULR):</strong> Materials are segmented into concepts, definitions, and equations with source provenance.</li>
          <li><strong>Learning Experience Layer:</strong> Explore concepts, run section &amp; notes analysis, practise quizzes, and schedule spaced revision.</li>
        </ol>
      </div>
    </div>

    <ToastContainer />
  </div>
</template>

<style scoped>
.workspace {
  display: grid;
  grid-template-columns: var(--sidebar-width) minmax(0, 1fr);
  min-height: 100vh;
  background: var(--color-bg);
  transition: grid-template-columns var(--duration-normal) var(--ease-standard);
}

.workspace--collapsed {
  grid-template-columns: var(--sidebar-collapsed-width) minmax(0, 1fr);
}

.sidebar {
  position: sticky;
  top: 0;
  height: 100vh;
  background: var(--color-forest);
  color: #e9eeea;
  display: flex;
  flex-direction: column;
  padding: var(--space-5) var(--space-4);
  gap: var(--space-5);
  z-index: 40;
}

.sidebar__top {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: var(--space-2);
}

.brand {
  display: flex;
  align-items: center;
  gap: var(--space-3);
  color: #ffffff;
  min-width: 0;
}

.brand__mark {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  width: 36px;
  height: 36px;
  border-radius: var(--radius-sm);
  background: var(--color-accent);
  color: #102521;
  flex-shrink: 0;
}

.brand__text {
  display: flex;
  flex-direction: column;
  line-height: 1.15;
}

.brand__name {
  font-weight: 700;
  font-size: var(--text-base);
  letter-spacing: 0.04em;
}

.brand__sub {
  font-size: 0.7rem;
  color: #b7c9c2;
}

.collapse-btn {
  border: 1px solid rgba(255, 255, 255, 0.16);
  background: rgba(255, 255, 255, 0.08);
  color: #d6e2dd;
  border-radius: var(--radius-sm);
  width: 34px;
  height: 34px;
  display: inline-flex;
  align-items: center;
  justify-content: center;
  cursor: pointer;
}

.nav {
  display: flex;
  flex-direction: column;
  gap: 0.25rem;
  flex: 1;
  overflow-y: auto;
}

.nav__link {
  display: flex;
  align-items: center;
  gap: var(--space-3);
  min-height: 44px;
  padding: 0.5rem 0.85rem;
  border-radius: var(--radius-pill);
  color: #c5d4cd;
  font-size: var(--text-sm);
  font-weight: 500;
  transition:
    background-color var(--duration-fast) var(--ease-standard),
    color var(--duration-fast) var(--ease-standard),
    transform var(--duration-fast) var(--ease-standard);
}

.nav__button {
  background: transparent;
  border: none;
  width: 100%;
  text-align: left;
  cursor: pointer;
}

.nav__link:hover {
  background: rgba(255, 255, 255, 0.09);
  color: #ffffff;
}

.nav__link--active {
  background: rgba(255, 255, 255, 0.16);
  color: #ffffff;
  font-weight: 600;
}

.nav__link--active.nav__link--teal {
  box-shadow: inset 3px 0 0 var(--color-teal);
}

.nav__link--active.nav__link--violet {
  box-shadow: inset 3px 0 0 #9d8df1;
}

.nav__link--active.nav__link--amber {
  box-shadow: inset 3px 0 0 var(--color-accent);
}

.nav__link--active.nav__link--cyan {
  box-shadow: inset 3px 0 0 #4cc3f0;
}

.nav__icon {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  flex-shrink: 0;
}

.nav__divider {
  height: 1px;
  background: rgba(255, 255, 255, 0.12);
  margin: var(--space-2) 0;
}

.sidebar-callout {
  background: #f9e6cf;
  color: #102521;
  border-radius: var(--radius-lg);
  padding: var(--space-4);
  display: flex;
  flex-direction: column;
  gap: var(--space-2);
}

.sidebar-callout__art {
  display: flex;
  justify-content: center;
}

.sidebar-callout__title {
  margin: 0;
  font-size: var(--text-sm);
  font-weight: 700;
}

.sidebar-callout__desc {
  margin: 0;
  font-size: var(--text-xs);
  color: #364a44;
  line-height: 1.4;
}

.sidebar-callout__cta {
  margin-top: var(--space-1);
  display: inline-flex;
  align-items: center;
  justify-content: space-between;
  min-height: 36px;
  background: #0e2b26;
  color: #ffffff;
  border-radius: var(--radius-pill);
  padding: 0.45rem 0.85rem;
  font-size: var(--text-xs);
  font-weight: 600;
}

.main-column {
  display: flex;
  flex-direction: column;
  min-width: 0;
}

.topbar {
  position: sticky;
  top: 0;
  z-index: 25;
  height: var(--topbar-height);
  background: var(--color-bg);
  border-bottom: 1px solid var(--color-border);
  padding: 0 var(--space-8);
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: var(--space-4);
}

.topbar__left {
  display: flex;
  align-items: center;
  gap: var(--space-3);
  flex: 1;
  min-width: 0;
}

.mobile-toggle {
  display: none;
  min-width: 44px;
  min-height: 44px;
  align-items: center;
  justify-content: center;
  border: 1px solid var(--color-border-strong);
  background: var(--color-surface);
  color: var(--color-text);
  border-radius: var(--radius-sm);
  cursor: pointer;
}

.search-box {
  position: relative;
  max-width: 420px;
  width: 100%;
}

.search-box__icon {
  position: absolute;
  left: 0.9rem;
  top: 50%;
  transform: translateY(-50%);
  color: var(--color-text-subtle);
  pointer-events: none;
}

.search-box__input {
  width: 100%;
  min-height: 40px;
  padding: 0.45rem 0.9rem 0.45rem 2.4rem;
  border-radius: var(--radius-pill);
  border: 1px solid var(--color-border);
  background: var(--color-surface);
  color: var(--color-text);
  font-size: var(--text-sm);
}

.topbar__right {
  display: flex;
  align-items: center;
  gap: var(--space-2);
  flex-shrink: 0;
}

.date-pill {
  font-size: var(--text-xs);
  font-weight: 600;
  color: var(--color-text-muted);
  padding: 0.35rem 0.7rem;
  border-radius: var(--radius-pill);
  background: var(--color-surface);
  border: 1px solid var(--color-border);
}

.status-pill {
  display: inline-flex;
  align-items: center;
  gap: 0.4rem;
  font-size: var(--text-xs);
  font-weight: 600;
  padding: 0.35rem 0.7rem;
  border-radius: var(--radius-pill);
  background: var(--color-surface-muted);
  color: var(--color-text-muted);
}

.status-pill__dot {
  width: 7px;
  height: 7px;
  border-radius: 50%;
  background: currentColor;
}

.status-pill--ok {
  background: var(--color-success-soft);
  color: var(--color-success);
}

.status-pill--err {
  background: var(--color-error-soft);
  color: var(--color-error);
}

.notif-wrap {
  position: relative;
}

.icon-btn {
  width: 40px;
  height: 40px;
  border-radius: var(--radius-pill);
  border: 1px solid var(--color-border);
  background: var(--color-surface);
  color: var(--color-text);
  display: inline-flex;
  align-items: center;
  justify-content: center;
  cursor: pointer;
}

.popover {
  position: absolute;
  right: 0;
  top: calc(100% + 0.5rem);
  width: 280px;
  background: var(--color-surface);
  border: 1px solid var(--color-border);
  border-radius: var(--radius-md);
  box-shadow: var(--shadow-md);
  padding: var(--space-4);
  z-index: 40;
}

.popover__title {
  margin: 0 0 var(--space-2);
  font-size: var(--text-sm);
  font-weight: 600;
}

.popover__empty {
  margin: 0;
  font-size: var(--text-xs);
  color: var(--color-text-muted);
}

.popover__list {
  margin: 0;
  padding-left: 1rem;
  font-size: var(--text-xs);
  display: flex;
  flex-direction: column;
  gap: 0.4rem;
}

.profile-chip {
  display: inline-flex;
  align-items: center;
  gap: var(--space-2);
  background: var(--color-surface);
  border: 1px solid var(--color-border);
  border-radius: var(--radius-pill);
  padding: 0.25rem 0.65rem 0.25rem 0.3rem;
}

.profile-chip__avatar {
  width: 28px;
  height: 28px;
  border-radius: 50%;
  background: var(--color-primary);
  color: #ffffff;
  font-size: 0.7rem;
  font-weight: 700;
  display: inline-flex;
  align-items: center;
  justify-content: center;
}

.profile-chip__name {
  font-size: var(--text-xs);
  font-weight: 600;
}

.profile-chip__out {
  border: none;
  background: transparent;
  color: var(--color-text-muted);
  font-size: var(--text-xs);
  cursor: pointer;
  padding: 0 0.25rem;
}

.auth-links {
  display: flex;
  align-items: center;
  gap: var(--space-2);
}

.content {
  padding: var(--space-6) var(--space-8) var(--space-10);
  max-width: 1360px;
  width: 100%;
}

.mobile-bottom-nav {
  display: none;
}

.backdrop {
  display: none;
}

.modal-backdrop {
  position: fixed;
  inset: 0;
  background: rgba(14, 43, 38, 0.55);
  display: flex;
  align-items: center;
  justify-content: center;
  padding: var(--space-4);
  z-index: 70;
}

.modal {
  max-width: 500px;
  width: 100%;
}

.modal__header {
  display: flex;
  align-items: center;
  justify-content: space-between;
  margin-bottom: var(--space-2);
}

.modal__header h2 {
  margin: 0;
  font-size: var(--text-xl);
}

.modal__lead {
  margin: 0 0 var(--space-4);
  color: var(--color-primary);
  font-weight: 600;
  font-size: var(--text-sm);
}

.modal__steps {
  margin: 0;
  padding-left: 1.2rem;
  display: flex;
  flex-direction: column;
  gap: var(--space-3);
  font-size: var(--text-sm);
  color: var(--color-text-muted);
}

@media (max-width: 960px) {
  .workspace,
  .workspace--collapsed {
    grid-template-columns: 1fr;
  }

  .sidebar {
    position: fixed;
    left: 0;
    top: 0;
    bottom: 0;
    width: var(--sidebar-width);
    transform: translateX(-100%);
    transition: transform var(--duration-normal) var(--ease-standard);
  }

  .sidebar--open {
    transform: translateX(0);
  }

  .collapse-btn {
    display: none;
  }

  .backdrop {
    display: block;
    position: fixed;
    inset: 0;
    background: rgba(14, 43, 38, 0.48);
    z-index: 35;
  }

  .mobile-toggle {
    display: inline-flex;
  }

  .topbar {
    padding: var(--space-2) var(--space-4);
    height: auto;
    min-height: var(--topbar-height);
  }

  .date-pill {
    display: none;
  }

  .content {
    padding: var(--space-4) var(--space-4) calc(var(--mobile-nav-height) + var(--space-8));
  }

  .mobile-bottom-nav {
    position: fixed;
    left: 0;
    right: 0;
    bottom: 0;
    z-index: 30;
    display: grid;
    grid-template-columns: repeat(5, 1fr);
    background: var(--color-surface);
    border-top: 1px solid var(--color-border);
    padding: 0.25rem 0.25rem calc(0.25rem + env(safe-area-inset-bottom));
    min-height: var(--mobile-nav-height);
  }

  .mobile-tab {
    display: flex;
    align-items: center;
    justify-content: center;
    min-height: 44px;
    font-size: 0.72rem;
    font-weight: 600;
    color: var(--color-text-muted);
    border-radius: var(--radius-sm);
  }

  .mobile-tab--active {
    color: var(--color-primary);
    background: var(--color-primary-soft);
  }
}

@media (max-width: 640px) {
  .search-box {
    display: none;
  }

  .status-pill__text {
    display: none;
  }

  .status-pill {
    padding: 0.4rem;
  }

  .profile-chip__name {
    display: none;
  }
}
</style>
