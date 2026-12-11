import { createRouter, createWebHistory, type RouteRecordRaw } from 'vue-router'

export const routes: RouteRecordRaw[] = [
  { path: '/', name: 'dashboard', component: () => import('@/views/DashboardView.vue') },
  { path: '/login', name: 'login', component: () => import('@/views/LoginView.vue') },
  { path: '/register', name: 'register', component: () => import('@/views/RegisterView.vue') },
  { path: '/materials', name: 'materials', component: () => import('@/views/MaterialsView.vue') },
  { path: '/library', name: 'library', component: () => import('@/views/LibraryView.vue') },
  { path: '/explore', name: 'explore', component: () => import('@/views/ExploreView.vue') },
  { path: '/practice', name: 'practice', component: () => import('@/views/PracticeView.vue') },
  { path: '/revision', name: 'revision', component: () => import('@/views/RevisionView.vue') },
  { path: '/settings', name: 'settings', component: () => import('@/views/SettingsView.vue') },
]

export const router = createRouter({
  history: createWebHistory(),
  routes,
})

export default router
