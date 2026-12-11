import { defineStore } from 'pinia'
import { computed, ref } from 'vue'
import {
  fetchCurrentUser,
  fetchHealth,
  fetchMaterialStatus,
  fetchReadiness,
  loginUser,
  registerUser,
  uploadMaterial,
  type HealthStatus,
  type MaterialUploadResponse,
  type ReadinessStatus,
  type UserProfile,
} from '@/services/api'

export interface TrackedMaterial extends MaterialUploadResponse {
  uploadedAt: string
}

export interface ToastItem {
  id: number
  kind: 'info' | 'success' | 'error'
  message: string
}

const TOKEN_STORAGE_KEY = 'bridge_access_token'
const MATERIALS_STORAGE_KEY = 'bridge_session_materials'

function readStoredMaterials(): TrackedMaterial[] {
  try {
    const raw = localStorage.getItem(MATERIALS_STORAGE_KEY)
    if (!raw) return []
    return JSON.parse(raw) as TrackedMaterial[]
  } catch {
    return []
  }
}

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
  const authLoading = ref(false)
  const authError = ref<string | null>(null)

  const materials = ref<TrackedMaterial[]>(
    typeof localStorage !== 'undefined' ? readStoredMaterials() : [],
  )
  const uploadingMaterial = ref(false)
  const uploadError = ref<string | null>(null)

  const searchQuery = ref('')
  const toasts = ref<ToastItem[]>([])
  let nextToastId = 1

  const isAuthenticated = computed(() => Boolean(token.value))
  const totalExtractedConcepts = computed(() =>
    materials.value.reduce((acc, item) => acc + (item.ulr_concept_count || 0), 0),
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

  function persistMaterials(): void {
    try {
      localStorage.setItem(MATERIALS_STORAGE_KEY, JSON.stringify(materials.value))
    } catch {
      // Ignore storage quota errors
    }
  }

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

  async function loadUser(): Promise<void> {
    if (!token.value) {
      user.value = null
      return
    }
    try {
      user.value = await fetchCurrentUser(token.value)
    } catch {
      logout(false)
    }
  }

  async function login(email: string, password: string): Promise<boolean> {
    authLoading.value = true
    authError.value = null
    try {
      const res = await loginUser(email, password)
      token.value = res.access_token
      localStorage.setItem(TOKEN_STORAGE_KEY, res.access_token)
      await loadUser()
      pushToast('Signed in to BRIDGE.', 'success')
      return true
    } catch (err) {
      authError.value = err instanceof Error ? err.message : 'Sign in failed'
      return false
    } finally {
      authLoading.value = false
    }
  }

  async function register(email: string, displayName: string, password: string): Promise<boolean> {
    authLoading.value = true
    authError.value = null
    try {
      const res = await registerUser(email, displayName, password)
      token.value = res.access_token
      localStorage.setItem(TOKEN_STORAGE_KEY, res.access_token)
      await loadUser()
      pushToast('Account created and signed in.', 'success')
      return true
    } catch (err) {
      authError.value = err instanceof Error ? err.message : 'Registration failed'
      return false
    } finally {
      authLoading.value = false
    }
  }

  function logout(notify = true): void {
    token.value = null
    user.value = null
    localStorage.removeItem(TOKEN_STORAGE_KEY)
    if (notify) {
      pushToast('Signed out.', 'info')
    }
  }

  async function uploadNewMaterial(file: File): Promise<TrackedMaterial | null> {
    if (!token.value) {
      uploadError.value = 'Please sign in before uploading materials.'
      pushToast(uploadError.value, 'error')
      return null
    }
    uploadingMaterial.value = true
    uploadError.value = null
    try {
      const uploaded = await uploadMaterial(file, token.value)
      const tracked: TrackedMaterial = {
        ...uploaded,
        uploadedAt: new Date().toISOString(),
      }
      materials.value = [tracked, ...materials.value]
      persistMaterials()
      pushToast(`Uploaded "${uploaded.filename}" (${uploaded.ulr_concept_count} concepts).`, 'success')
      return tracked
    } catch (err) {
      uploadError.value = err instanceof Error ? err.message : 'Upload failed'
      pushToast(uploadError.value, 'error')
      return null
    } finally {
      uploadingMaterial.value = false
    }
  }

  async function refreshMaterialStatus(sourceId: string): Promise<void> {
    if (!token.value) return
    try {
      const updated = await fetchMaterialStatus(sourceId, token.value)
      materials.value = materials.value.map((item) =>
        item.source_id === sourceId ? { ...item, status: updated.status } : item,
      )
      persistMaterials()
    } catch (err) {
      pushToast(err instanceof Error ? err.message : 'Failed to refresh status', 'error')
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
    authLoading,
    authError,
    isAuthenticated,
    materials,
    uploadingMaterial,
    uploadError,
    totalExtractedConcepts,
    searchQuery,
    toasts,
    pushToast,
    dismissToast,
    checkBackendHealth,
    checkBackendReadiness,
    loadUser,
    login,
    register,
    logout,
    uploadNewMaterial,
    refreshMaterialStatus,
  }
})
