import { defineStore } from 'pinia'
import { ref } from 'vue'
import {
  createConnection,
  deleteConnection,
  deleteTaskPreference,
  fetchCatalogModels,
  fetchConnections,
  fetchHubStatus,
  fetchPreferences,
  fetchRoutingPreferences,
  fetchTasks,
  fetchUsageEvents,
  fetchUsageSummary,
  refreshCatalogModels,
  replaceCredential,
  testCatalogModel,
  testConnection,
  updateDefaultPreference,
  updateRoutingPreferences,
  updateTaskPreference,
  type HubStatus,
  type LearningTaskInfo,
  type ModelPreference,
  type ModelTestResponse,
  type NormalizedModel,
  type ProviderConnection,
  type ProviderId,
  type RoutingPreferences,
  type UsageEventItem,
  type UsageSummary,
} from '@/services/aiHubApi'
import { useAppStore } from './app'

export const useAIHubStore = defineStore('aiHub', () => {
  const appStore = useAppStore()

  const hubStatus = ref<HubStatus | null>(null)
  const connections = ref<ProviderConnection[]>([])
  const models = ref<NormalizedModel[]>([])
  const modelsTotal = ref(0)
  const defaultPreference = ref<ModelPreference | null>(null)
  const taskPreferences = ref<ModelPreference[]>([])
  const tasks = ref<LearningTaskInfo[]>([])
  const routingPreferences = ref<RoutingPreferences>({
    routing_mode: 'default',
    fallback_policy: 'none',
    provider_priority: ['gemini', 'anthropic', 'openrouter'],
    prefer_free: true,
    allow_paid: true,
    unknown_price_policy: 'allow',
    max_estimated_cost_usd: null,
    automatic_selection_enabled: false,
  })
  const usageSummary = ref<UsageSummary | null>(null)
  const usageEvents = ref<UsageEventItem[]>([])

  const loadingHub = ref(false)
  const loadingModels = ref(false)
  const errorMessage = ref<string | null>(null)
  let modelSearchSeq = 0

  function requireToken(): string {
    if (!appStore.token) {
      throw new Error('Sign in to manage AI provider connections.')
    }
    return appStore.token
  }

  async function loadAll(): Promise<void> {
    if (!appStore.token) return
    loadingHub.value = true
    errorMessage.value = null
    try {
      const tok = appStore.token
      const [status, conns, prefs, taskList, routing, summary, events] = await Promise.all([
        fetchHubStatus(tok),
        fetchConnections(tok),
        fetchPreferences(tok),
        fetchTasks(tok),
        fetchRoutingPreferences(tok),
        fetchUsageSummary(tok),
        fetchUsageEvents(tok),
      ])
      hubStatus.value = status
      connections.value = conns
      defaultPreference.value = prefs.default_preference
      taskPreferences.value = prefs.task_preferences
      tasks.value = taskList
      routingPreferences.value = routing
      usageSummary.value = summary
      usageEvents.value = events
    } catch (err) {
      errorMessage.value = err instanceof Error ? err.message : 'Unable to load AI Hub.'
    } finally {
      loadingHub.value = false
    }
  }

  async function searchModels(params: {
    provider?: ProviderId | ''
    search?: string
    free_only?: boolean
    input_modality?: string
    capability?: string
    sort_by?: string
    page?: number
    page_size?: number
  }): Promise<void> {
    if (!appStore.token) return
    const seq = ++modelSearchSeq
    loadingModels.value = true
    try {
      const res = await fetchCatalogModels(appStore.token, params)
      if (seq !== modelSearchSeq) return
      models.value = res.items
      modelsTotal.value = res.total
    } finally {
      if (seq === modelSearchSeq) {
        loadingModels.value = false
      }
    }
  }

  async function refreshCatalogue(provider?: ProviderId): Promise<void> {
    const tok = requireToken()
    await refreshCatalogModels(tok, provider)
  }

  async function connectProvider(providerId: ProviderId, apiKey: string): Promise<ProviderConnection> {
    const tok = requireToken()
    const conn = await createConnection(tok, { provider_id: providerId, api_key: apiKey })
    await loadAll()
    return conn
  }

  async function testProviderConnection(connectionId: string) {
    const tok = requireToken()
    const res = await testConnection(tok, connectionId)
    await loadAll()
    return res
  }

  async function updateProviderCredential(connectionId: string, apiKey: string) {
    const tok = requireToken()
    const res = await replaceCredential(tok, connectionId, apiKey)
    await loadAll()
    return res
  }

  async function disconnectProvider(connectionId: string): Promise<void> {
    const tok = requireToken()
    await deleteConnection(tok, connectionId)
    await loadAll()
  }

  async function runModelTest(provider: ProviderId, modelId: string): Promise<ModelTestResponse> {
    const tok = requireToken()
    const res = await testCatalogModel(tok, provider, modelId)
    usageSummary.value = await fetchUsageSummary(tok)
    usageEvents.value = await fetchUsageEvents(tok)
    return res
  }

  async function setDefaultModel(
    providerId: ProviderId | null,
    modelId: string | null,
    selectionMode: 'specific' | 'auto' | 'bridge_managed' = 'specific',
  ): Promise<void> {
    const tok = requireToken()
    defaultPreference.value = await updateDefaultPreference(tok, {
      provider_id: providerId,
      model_id: modelId,
      selection_mode: selectionMode,
    })
  }

  async function setTaskModel(
    taskId: string,
    providerId: ProviderId | null,
    modelId: string | null,
    selectionMode: 'inherit' | 'specific' | 'auto',
  ): Promise<void> {
    const tok = requireToken()
    if (selectionMode === 'inherit') {
      await deleteTaskPreference(tok, taskId)
      taskPreferences.value = taskPreferences.value.filter((p) => p.task_id !== taskId)
      return
    }
    const updated = await updateTaskPreference(tok, taskId, {
      provider_id: providerId,
      model_id: modelId,
      selection_mode: selectionMode,
    })
    const rest = taskPreferences.value.filter((p) => p.task_id !== taskId)
    taskPreferences.value = [...rest, updated]
  }

  async function saveRoutingPreferences(next: RoutingPreferences): Promise<void> {
    const tok = requireToken()
    routingPreferences.value = await updateRoutingPreferences(tok, next)
  }

  return {
    hubStatus,
    connections,
    models,
    modelsTotal,
    defaultPreference,
    taskPreferences,
    tasks,
    routingPreferences,
    usageSummary,
    usageEvents,
    loadingHub,
    loadingModels,
    errorMessage,
    loadAll,
    searchModels,
    refreshCatalogue,
    connectProvider,
    testProviderConnection,
    updateProviderCredential,
    disconnectProvider,
    runModelTest,
    setDefaultModel,
    setTaskModel,
    saveRoutingPreferences,
  }
})
