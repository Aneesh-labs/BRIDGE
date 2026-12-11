import { createRouter, createWebHistory, type RouteRecordRaw } from 'vue-router'
import { useAppStore } from '@/stores/app'

export const routes: RouteRecordRaw[] = [
  { path: '/', name: 'dashboard', component: () => import('@/views/DashboardView.vue') },
  {
    path: '/login',
    name: 'login',
    meta: { guestOnly: true },
    component: () => import('@/views/LoginView.vue'),
  },
  {
    path: '/register',
    name: 'register',
    meta: { guestOnly: true },
    component: () => import('@/views/RegisterView.vue'),
  },
  {
    path: '/materials',
    name: 'materials',
    meta: { requiresAuth: true },
    component: () => import('@/views/MaterialsView.vue'),
  },
  { path: '/library', name: 'library', component: () => import('@/views/LibraryView.vue') },
  { path: '/explore', name: 'explore', component: () => import('@/views/ExploreView.vue') },
  { path: '/practice', name: 'practice', component: () => import('@/views/PracticeView.vue') },
  { path: '/revision', name: 'revision', component: () => import('@/views/RevisionView.vue') },
  { path: '/settings', name: 'settings', component: () => import('@/views/SettingsView.vue') },
]

export function createAppRouter(history = createWebHistory()) {
  const router = createRouter({
    history,
    routes,
  })

  router.beforeEach(async (to) => {
    const store = useAppStore()
    if (store.token && !store.sessionInitialized) {
      await store.initSession()
    }
    if (to.meta.requiresAuth && !store.isAuthenticated) {
      return {
        path: '/login',
        query: { redirect: to.fullPath },
      }
    }
    if (to.meta.guestOnly && store.isAuthenticated) {
      return { path: '/' }
    }
    return true
  })

  return router
}

export const router = createAppRouter()

export default router
