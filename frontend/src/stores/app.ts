import { defineStore } from 'pinia'
import { computed, ref } from 'vue'
import {
  ApiError,
  deleteMaterial,
  fetchAIStatus,
  fetchCurrentUser,
  fetchHealth,
  fetchLearningHistory,
  fetchMaterials,
  fetchMaterialStatus,
  fetchReadiness,
  fetchRevisionPlans,
  fetchULRKnowledge,
  loginUser,
  registerUser,
  setUnauthorizedHandler,
  uploadMaterial,
  type AIStatusResponse,
  type HealthStatus,
  type LearningHistoryResponse,
  type MaterialStatusResponse,
  type ReadinessStatus,
  type RevisionPlanResponse,
  type ULRKnowledgeOverview,
  type UserProfile,
} from '@/services/api'

export interface MaterialItem extends MaterialStatusResponse {
  artifact_id?: string
  segment_count?: number
  warnings?: string[]
}

export interface ToastItem {
  id: number
  kind: 'info' | 'success' | 'error'
  message: string
}

const TOKEN_STORAGE_KEY = 'bridge_access_token'
const THEME_STORAGE_KEY = 'bridge_theme'

export type ThemeMode = 'light' | 'dark'

export const useAppStore = defineStore('app', () => {
  const health = ref<HealthStatus | null>(null)
  const healthError = ref<string | null>(null)
  const loadingHealth = ref(false)

  const readiness = ref<ReadinessStatus | null>(null)
  const loadingReadiness = ref(false)

  const token = ref<string | null>(
    typeof localStorage !== 'undefined' ? localStorage.getItem(TOKEN_STORAGE_KEY) : null,
  )
  const user = ref<UserProfile | null>(null)
  const sessionInitialized = ref(false)
  const authLoading = ref(false)
  const authError = ref<string | null>(null)
  const authFieldErrors = ref<Record<string, string>>({})

  const materials = ref<MaterialItem[]>([])
  const loadingMaterials = ref(false)
  const materialsError = ref<string | null>(null)
  const uploadingMaterial = ref(false)
  const uploadError = ref<string | null>(null)

  const ulrKnowledge = ref<ULRKnowledgeOverview | null>(null)
  const learningHistory = ref<LearningHistoryResponse | null>(null)
  const revisionPlans = ref<RevisionPlanResponse[]>([])
  const aiStatus = ref<AIStatusResponse | null>(null)

  const searchQuery = ref('')
  const toasts = ref<ToastItem[]>([])
  const theme = ref<ThemeMode>(
    typeof localStorage !== 'undefined' && localStorage.getItem(THEME_STORAGE_KEY) === 'dark'
      ? 'dark'
      : 'light',
  )
  let nextToastId = 1

  function applyTheme(): void {
    if (typeof document !== 'undefined') {
      document.documentElement.dataset.theme = theme.value
    }
  }

  function toggleTheme(): void {
    theme.value = theme.value === 'light' ? 'dark' : 'light'
    if (typeof localStorage !== 'undefined') {
      localStorage.setItem(THEME_STORAGE_KEY, theme.value)
    }
    applyTheme()
  }

  const isAuthenticated = computed(() => Boolean(token.value))
  const totalSegments = computed(() =>
    materials.value.reduce(
      (acc, item) => acc + (item.segment_count ?? item.ulr_summary?.segment_count ?? 0),
      0,
    ),
  )

  function pushToast(message: string, kind: ToastItem['kind'] = 'info'): void {
    const id = nextToastId++
    toasts.value.push({ id, kind, message })
    if (typeof window !== 'undefined') {
      window.setTimeout(() => dismissToast(id), 4500)
    }
  }

  function dismissToast(id: number): void {
    toasts.value = toasts.value.filter((t) => t.id !== id)
  }

  function clearAuthState(): void {
    token.value = null
    user.value = null
    materials.value = []
    ulrKnowledge.value = null
    learningHistory.value = null
    revisionPlans.value = []
    materialsError.value = null
    uploadError.value = null
    if (typeof localStorage !== 'undefined') {
      localStorage.removeItem(TOKEN_STORAGE_KEY)
    }
  }

  setUnauthorizedHandler(() => {
    if (token.value) {
      clearAuthState()
      pushToast('Your session expired. Please sign in again.', 'error')
    }
  })

  async function checkBackendHealth(): Promise<void> {
    loadingHealth.value = true
    healthError.value = null
    try {
      health.value = await fetchHealth()
    } catch (err) {
      healthError.value = err instanceof Error ? err.message : 'Unable to reach backend'
    } finally {
      loadingHealth.value = false
    }
  }

  async function checkBackendReadiness(): Promise<void> {
    loadingReadiness.value = true
    try {
      readiness.value = await fetchReadiness()
    } catch {
      readiness.value = {
        status: 'not_ready',
        database: 'unreachable',
        detail: 'Unable to reach readiness endpoint.',
        timestamp: new Date().toISOString(),
      }
    } finally {
      loadingReadiness.value = false
    }
  }

  async function loadMaterials(): Promise<void> {
    if (!token.value) {
      materials.value = []
      return
    }
    loadingMaterials.value = true
    materialsError.value = null
    try {
      const list = await fetchMaterials(token.value)
      const existingById = new Map(materials.value.map((m) => [m.source_id, m]))
      materials.value = list.map((item) => {
        const prev = existingById.get(item.source_id)
        return {
          ...item,
          artifact_id: prev?.artifact_id,
          segment_count: prev?.segment_count,
          warnings: prev?.warnings,
        }
      })
    } catch (err) {
      materialsError.value = err instanceof Error ? err.message : 'Unable to load materials'
    } finally {
      loadingMaterials.value = false
    }
  }

  async function loadUser(): Promise<void> {
    if (!token.value) {
      user.value = null
      return
    }
    try {
      user.value = await fetchCurrentUser(token.value)
    } catch {
      clearAuthState()
    }
  }

  async function initSession(): Promise<void> {
    if (sessionInitialized.value) return
    sessionInitialized.value = true
    if (token.value) {
      await loadUser()
      if (token.value) {
        await loadMaterials()
      }
    }
  }

  async function login(email: string, password: string): Promise<boolean> {
    authLoading.value = true
    authError.value = null
    authFieldErrors.value = {}
    try {
      const res = await loginUser(email, password)
      token.value = res.access_token
      if (typeof localStorage !== 'undefined') {
        localStorage.setItem(TOKEN_STORAGE_KEY, res.access_token)
      }
      user.value = {
        user_id: res.user_id,
        email: res.email,
        display_name: res.display_name,
        account_status: 'active',
      }
      sessionInitialized.value = true
      await loadUser()
      await loadMaterials()
      pushToast(`Welcome back, ${res.display_name}.`, 'success')
      return true
    } catch (err) {
      authError.value = err instanceof Error ? err.message : 'Sign in failed'
      if (err instanceof ApiError) {
        authFieldErrors.value = err.fieldErrors
      }
      return false
    } finally {
      authLoading.value = false
    }
  }

  async function register(email: string, displayName: string, password: string): Promise<boolean> {
    authLoading.value = true
    authError.value = null
    authFieldErrors.value = {}
    try {
      const res = await registerUser(email, displayName, password)
      token.value = res.access_token
      if (typeof localStorage !== 'undefined') {
        localStorage.setItem(TOKEN_STORAGE_KEY, res.access_token)
      }
      user.value = {
        user_id: res.user_id,
        email: res.email,
        display_name: res.display_name,
        account_status: 'active',
      }
      sessionInitialized.value = true
      await loadUser()
      await loadMaterials()
      pushToast('Account created and signed in.', 'success')
      return true
    } catch (err) {
      authError.value = err instanceof Error ? err.message : 'Registration failed'
      if (err instanceof ApiError) {
        authFieldErrors.value = err.fieldErrors
      }
      return false
    } finally {
      authLoading.value = false
    }
  }

  function logout(notify = true): void {
    clearAuthState()
    if (notify) {
      pushToast('Signed out.', 'info')
    }
  }

  async function uploadNewMaterial(file: File): Promise<MaterialItem | null> {
    if (!token.value) {
      uploadError.value = 'Please sign in before uploading materials.'
      pushToast(uploadError.value, 'error')
      return null
    }
    uploadingMaterial.value = true
    uploadError.value = null
    try {
      const uploaded = await uploadMaterial(file, token.value)
      const statusDetail = await fetchMaterialStatus(uploaded.source_id, token.value)
      const item: MaterialItem = {
        ...statusDetail,
        artifact_id: uploaded.artifact_id,
        segment_count: uploaded.segment_count,
        warnings: uploaded.warnings,
      }
      materials.value = [
        item,
        ...materials.value.filter((existing) => existing.source_id !== item.source_id),
      ]
      pushToast(
        `Uploaded "${uploaded.original_filename}" (${uploaded.segment_count} segments).`,
        'success',
      )
      return item
    } catch (err) {
      uploadError.value = err instanceof Error ? err.message : 'Upload failed'
      pushToast(uploadError.value, 'error')
      return null
    } finally {
      uploadingMaterial.value = false
    }
  }

  async function refreshMaterialStatus(sourceId: string): Promise<MaterialItem | null> {
    if (!token.value) return null
    try {
      const updated = await fetchMaterialStatus(sourceId, token.value)
      let matched: MaterialItem | null = null
      materials.value = materials.value.map((item) => {
        if (item.source_id === sourceId) {
          matched = { ...item, ...updated }
          return matched
        }
        return item
      })
      return matched
    } catch (err) {
      pushToast(err instanceof Error ? err.message : 'Failed to refresh status', 'error')
      return null
    }
  }

  async function removeMaterial(sourceId: string): Promise<void> {
    if (!token.value) return
    try {
      await deleteMaterial(sourceId, token.value)
      materials.value = materials.value.filter((item) => item.source_id !== sourceId)
      pushToast('Material deleted.', 'info')
    } catch (err) {
      pushToast(err instanceof Error ? err.message : 'Delete failed', 'error')
    }
  }

  async function loadULRKnowledge(query = ''): Promise<void> {
    if (!token.value) return
    try {
      ulrKnowledge.value = await fetchULRKnowledge(token.value, query)
    } catch {
      // Handled by api.ts unauthorized hook or view state
    }
  }

  async function loadLearningHistory(): Promise<void> {
    if (!token.value) return
    try {
      learningHistory.value = await fetchLearningHistory(token.value)
    } catch {
      // Ignore silent background refresh failures
    }
  }

  async function loadRevisionPlans(): Promise<void> {
    if (!token.value) return
    try {
      revisionPlans.value = await fetchRevisionPlans(token.value)
    } catch {
      // Ignore silent background refresh failures
    }
  }

  async function checkAIStatus(): Promise<void> {
    try {
      aiStatus.value = await fetchAIStatus()
    } catch {
      aiStatus.value = null
    }
  }

  return {
    health,
    healthError,
    loadingHealth,
    readiness,
    loadingReadiness,
    token,
    user,
    sessionInitialized,
    authLoading,
    authError,
    authFieldErrors,
    isAuthenticated,
    materials,
    loadingMaterials,
    materialsError,
    uploadingMaterial,
    uploadError,
    ulrKnowledge,
    learningHistory,
    revisionPlans,
    aiStatus,
    totalSegments,
    searchQuery,
    theme,
    applyTheme,
    toggleTheme,
    toasts,
    pushToast,
    dismissToast,
    checkBackendHealth,
    checkBackendReadiness,
    checkAIStatus,
    initSession,
    loadUser,
    loadMaterials,
    loadULRKnowledge,
    loadLearningHistory,
    loadRevisionPlans,
    login,
    register,
    logout,
    uploadNewMaterial,
    refreshMaterialStatus,
    removeMaterial,
  }
})
