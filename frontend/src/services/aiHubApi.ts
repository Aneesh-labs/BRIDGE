import { requestJson } from './api'

export type ProviderId = 'gemini' | 'anthropic' | 'openrouter'
export type CapabilitySupport = 'supported' | 'unsupported' | 'unknown'
export type FreeStatus = 'verified_zero_token_pricing' | 'paid' | 'unknown'

export interface HubStatus {
  byok_enabled: boolean
  encryption_configured: boolean
  connected_count: number
  bridge_managed_available: boolean
}

export interface ProviderConnection {
  id: string
  provider_id: ProviderId
  display_name: string
  status: string
  last_validated_at: string | null
  last_used_at: string | null
  created_at: string
}

export interface ConnectionTestResult {
  connection_id: string
  provider_id: ProviderId
  valid: boolean
  status: string
  message: string
}

export interface NormalizedModel {
  provider: ProviderId
  model_id: string
  display_name: string
  description: string | null
  model_organization: string
  context_window: number | null
  maximum_output_tokens: number | null
  input_modalities: string[]
  output_modalities: string[]
  capabilities: {
    vision: CapabilitySupport
    structured_output: CapabilitySupport
    json_schema: CapabilitySupport
    tool_calling: CapabilitySupport
    streaming: CapabilitySupport
    reasoning_controls: CapabilitySupport
    source: string
    confidence: string
  }
  pricing: {
    input_per_million: number | null
    output_per_million: number | null
    image_per_unit: number | null
    request_price: number | null
    currency: string
    source: string
  }
  free_status: FreeStatus
  availability: string
  lifecycle: string
  deprecation_date: string | null
  last_refreshed_at: string | null
}

export interface ModelListResponse {
  items: NormalizedModel[]
  total: number
  page: number
  page_size: number
}

export interface ModelTestResponse {
  provider: ProviderId
  model_id: string
  credential_valid: boolean
  generation_succeeded: boolean
  latency_ms: number
  sample_output: string | null
  error: string | null
}

export interface ModelPreference {
  scope: string
  task_id: string
  provider_id: ProviderId | null
  model_id: string | null
  selection_mode: 'inherit' | 'specific' | 'auto' | 'bridge_managed'
}

export interface PreferencesBundle {
  default_preference: ModelPreference | null
  task_preferences: ModelPreference[]
}

export interface LearningTaskInfo {
  task_id: string
  display_name: string
  description: string
  required_capabilities: string[]
  required_input_modalities: string[]
  required_output_format: string
  min_context_tokens: number
}

export interface RoutingPreferences {
  routing_mode: 'default' | 'auto'
  fallback_policy: 'none' | 'byok_only'
  provider_priority: ProviderId[]
  prefer_free: boolean
  allow_paid: boolean
  unknown_price_policy: 'allow' | 'reject'
  max_estimated_cost_usd: number | null
  automatic_selection_enabled: boolean
}

export interface UsageSummary {
  total_requests: number
  failed_requests: number
  fallback_events: number
  total_input_tokens: number
  total_output_tokens: number
  estimated_cost_usd: number
  provider_reported_cost_usd: number
}

export interface UsageEventItem {
  id: string
  request_id: string
  task_id: string
  provider_id: string
  model_id: string
  input_tokens: number | null
  output_tokens: number | null
  total_tokens: number | null
  estimated_cost_usd: number | null
  provider_reported_cost_usd: number | null
  cost_source: string
  duration_ms: number
  status: string
  fallback_used: boolean
  created_at: string
}

export const fetchHubStatus = (token: string) =>
  requestJson<HubStatus>('/ai/hub-status', { token })

export const fetchConnections = (token: string) =>
  requestJson<ProviderConnection[]>('/ai/connections', { token })

export const createConnection = (
  token: string,
  payload: { provider_id: ProviderId; api_key: string; display_name?: string },
) =>
  requestJson<ProviderConnection>('/ai/connections', {
    method: 'POST',
    token,
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(payload),
  })

export const testConnection = (token: string, connectionId: string) =>
  requestJson<ConnectionTestResult>(`/ai/connections/${encodeURIComponent(connectionId)}/test`, {
    method: 'POST',
    token,
  })

export const replaceCredential = (token: string, connectionId: string, apiKey: string) =>
  requestJson<ProviderConnection>(`/ai/connections/${encodeURIComponent(connectionId)}/credential`, {
    method: 'PUT',
    token,
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ api_key: apiKey }),
  })

export const deleteConnection = (token: string, connectionId: string) =>
  requestJson<void>(`/ai/connections/${encodeURIComponent(connectionId)}`, {
    method: 'DELETE',
    token,
  })

export const fetchCatalogModels = (
  token: string,
  params: {
    provider?: ProviderId | ''
    search?: string
    free_only?: boolean
    input_modality?: string
    capability?: string
    sort_by?: string
    page?: number
    page_size?: number
  } = {},
) => {
  const q = new URLSearchParams()
  if (params.provider) q.set('provider', params.provider)
  if (params.search?.trim()) q.set('search', params.search.trim())
  if (params.free_only) q.set('free_only', 'true')
  if (params.input_modality) q.set('input_modality', params.input_modality)
  if (params.capability) q.set('capability', params.capability)
  if (params.sort_by) q.set('sort_by', params.sort_by)
  q.set('page', String(params.page ?? 1))
  q.set('page_size', String(params.page_size ?? 24))
  return requestJson<ModelListResponse>(`/ai/models?${q.toString()}`, { token })
}

export const refreshCatalogModels = (token: string, provider?: ProviderId) =>
  requestJson<Record<string, { model_count: number; last_error: string | null; is_stale: boolean }>>(
    '/ai/models/refresh',
    {
      method: 'POST',
      token,
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(provider ? { provider } : {}),
    },
  )

export const testCatalogModel = (token: string, provider: ProviderId, modelId: string) =>
  requestJson<ModelTestResponse>('/ai/models/test', {
    method: 'POST',
    token,
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ provider, model_id: modelId }),
  })

export const fetchPreferences = (token: string) =>
  requestJson<PreferencesBundle>('/ai/preferences', { token })

export const updateDefaultPreference = (
  token: string,
  payload: { provider_id: ProviderId | null; model_id: string | null; selection_mode: 'specific' | 'auto' | 'bridge_managed' },
) =>
  requestJson<ModelPreference>('/ai/preferences/default', {
    method: 'PUT',
    token,
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(payload),
  })

export const updateTaskPreference = (
  token: string,
  taskId: string,
  payload: { provider_id: ProviderId | null; model_id: string | null; selection_mode: 'inherit' | 'specific' | 'auto' },
) =>
  requestJson<ModelPreference>(`/ai/preferences/tasks/${encodeURIComponent(taskId)}`, {
    method: 'PUT',
    token,
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(payload),
  })

export const deleteTaskPreference = (token: string, taskId: string) =>
  requestJson<void>(`/ai/preferences/tasks/${encodeURIComponent(taskId)}`, {
    method: 'DELETE',
    token,
  })

export const fetchTasks = (token: string) =>
  requestJson<LearningTaskInfo[]>('/ai/tasks', { token })

export const checkCompatibility = (
  token: string,
  payload: { provider: ProviderId; model_id: string; task_id: string },
) =>
  requestJson<{ compatible: boolean; reasons: string[]; warnings: string[] }>('/ai/compatibility/check', {
    method: 'POST',
    token,
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(payload),
  })

export const fetchRoutingPreferences = (token: string) =>
  requestJson<RoutingPreferences>('/ai/routing/preferences', { token })

export const updateRoutingPreferences = (token: string, payload: RoutingPreferences) =>
  requestJson<RoutingPreferences>('/ai/routing/preferences', {
    method: 'PUT',
    token,
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(payload),
  })

export const fetchUsageSummary = (token: string) =>
  requestJson<UsageSummary>('/ai/usage/summary', { token })

export const fetchUsageEvents = (token: string, limit = 50) =>
  requestJson<UsageEventItem[]>(`/ai/usage/events?limit=${limit}`, { token })
