import { defineStore } from 'pinia'
import { ref } from 'vue'
import { fetchHealth, type HealthStatus } from '@/services/api'

export const useAppStore = defineStore('app', () => {
  const health = ref<HealthStatus | null>(null)
  const healthError = ref<string | null>(null)
  const loadingHealth = ref(false)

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

  return {
    health,
    healthError,
    loadingHealth,
    checkBackendHealth,
  }
})
