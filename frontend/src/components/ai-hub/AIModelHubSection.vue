<script setup lang="ts">
import { computed, onMounted, ref, watch } from 'vue'
import { useAIHubStore } from '@/stores/aiHub'
import { useAppStore } from '@/stores/app'
import type {
  ModelTestResponse,
  NormalizedModel,
  ProviderConnection,
  ProviderId,
  RoutingPreferences,
} from '@/services/aiHubApi'

type HubTab = 'overview' | 'connections' | 'explorer' | 'tasks' | 'routing' | 'usage'

const appStore = useAppStore()
const hub = useAIHubStore()

const activeTab = ref<HubTab>('overview')

// Connect / Replace Key dialog state (never persisted in Pinia or localStorage)
const connectDialogOpen = ref(false)
const connectProviderId = ref<ProviderId>('openrouter')
const connectMode = ref<'create' | 'replace'>('create')
const replaceConnectionId = ref<string | null>(null)
const apiKeyInput = ref('')
const showApiKey = ref(false)
const submittingKey = ref(false)
const keyFeedback = ref<{ type: 'ok' | 'err'; text: string } | null>(null)

// Disconnect confirmation
const disconnectTarget = ref<ProviderConnection | null>(null)

// Explorer filters
const searchQuery = ref('')
const filterProvider = ref<ProviderId | ''>('')
const filterFreeOnly = ref(false)
const filterModality = ref('')
const filterCapability = ref('')
const sortBy = ref('name')
const currentPage = ref(1)
const selectedModel = ref<NormalizedModel | null>(null)
const modelTestResult = ref<ModelTestResponse | null>(null)
const testingModel = ref(false)
const assignTaskTarget = ref('general_explanation')

// Routing form
const routingForm = ref<RoutingPreferences>({ ...hub.routingPreferences })
const savingRouting = ref(false)
const routingSavedMsg = ref<string | null>(null)

let searchDebounce: number | null = null

const providerCatalogMeta: Array<{
  id: ProviderId
  name: string
  subtitle: string
  keyHint: string
}> = [
  {
    id: 'gemini',
    name: 'Google AI (Gemini)',
    subtitle: 'Gemini Developer API with multimodal & structured output support.',
    keyHint: 'Obtain an API key from Google AI Studio (aistudio.google.com).',
  },
  {
    id: 'anthropic',
    name: 'Anthropic (Claude)',
    subtitle: 'Claude API with dynamic model & lifecycle discovery.',
    keyHint: 'Obtain an API key from the Anthropic Console (console.anthropic.com).',
  },
  {
    id: 'openrouter',
    name: 'OpenRouter',
    subtitle: 'Gateway provider giving unified access to multiple model organisations and free tiers.',
    keyHint: 'Obtain an API key from OpenRouter (openrouter.ai/keys).',
  },
]

const connectedCount = computed(
  () => hub.connections.filter((c) => c.status === 'connected').length,
)

function getConnection(providerId: ProviderId): ProviderConnection | undefined {
  return hub.connections.find((c) => c.provider_id === providerId)
}

function getTaskPref(taskId: string) {
  return hub.taskPreferences.find((p) => p.task_id === taskId)
}

function openConnectModal(providerId: ProviderId, existingConn?: ProviderConnection) {
  connectProviderId.value = providerId
  connectMode.value = existingConn ? 'replace' : 'create'
  replaceConnectionId.value = existingConn ? existingConn.id : null
  apiKeyInput.value = ''
  showApiKey.value = false
  keyFeedback.value = null
  connectDialogOpen.value = true
}

function closeConnectModal() {
  apiKeyInput.value = ''
  showApiKey.value = false
  connectDialogOpen.value = false
}

async function submitProviderKey() {
  const keyVal = apiKeyInput.value.trim()
  if (keyVal.length < 6) {
    keyFeedback.value = { type: 'err', text: 'Please enter a valid API key.' }
    return
  }
  submittingKey.value = true
  keyFeedback.value = null
  try {
    if (connectMode.value === 'replace' && replaceConnectionId.value) {
      await hub.updateProviderCredential(replaceConnectionId.value, keyVal)
    } else {
      await hub.connectProvider(connectProviderId.value, keyVal)
    }
    apiKeyInput.value = ''
    keyFeedback.value = { type: 'ok', text: 'Credential saved securely.' }
    await runExplorerSearch()
    window.setTimeout(() => {
      connectDialogOpen.value = false
    }, 650)
  } catch (err) {
    keyFeedback.value = {
      type: 'err',
      text: err instanceof Error ? err.message : 'Unable to validate credential.',
    }
  } finally {
    submittingKey.value = false
  }
}

async function handleTestConnection(conn: ProviderConnection) {
  try {
    const res = await hub.testProviderConnection(conn.id)
    appStore.pushToast(res.message, res.valid ? 'success' : 'error')
  } catch (err) {
    appStore.pushToast(err instanceof Error ? err.message : 'Connection test failed.', 'error')
  }
}

async function confirmDisconnect() {
  if (!disconnectTarget.value) return
  try {
    await hub.disconnectProvider(disconnectTarget.value.id)
    appStore.pushToast(`Disconnected ${disconnectTarget.value.display_name}.`, 'info')
  } finally {
    disconnectTarget.value = null
  }
}

async function runExplorerSearch() {
  await hub.searchModels({
    provider: filterProvider.value,
    search: searchQuery.value,
    free_only: filterFreeOnly.value,
    input_modality: filterModality.value,
    capability: filterCapability.value,
    sort_by: sortBy.value,
    page: currentPage.value,
    page_size: 24,
  })
}

async function handleRefreshModels() {
  try {
    await hub.refreshCatalogue(filterProvider.value || undefined)
    await runExplorerSearch()
    appStore.pushToast('Model catalogue refreshed.', 'success')
  } catch (err) {
    appStore.pushToast(err instanceof Error ? err.message : 'Refresh failed.', 'error')
  }
}

async function handleTestModel(m: NormalizedModel) {
  testingModel.value = true
  modelTestResult.value = null
  try {
    modelTestResult.value = await hub.runModelTest(m.provider, m.model_id)
  } finally {
    testingModel.value = false
  }
}

async function handleSetDefault(m: NormalizedModel) {
  await hub.setDefaultModel(m.provider, m.model_id, 'specific')
  appStore.pushToast(`Default model set to ${m.display_name}.`, 'success')
}

async function handleAssignTask(m: NormalizedModel) {
  await hub.setTaskModel(assignTaskTarget.value, m.provider, m.model_id, 'specific')
  appStore.pushToast(`Assigned ${m.display_name} to ${assignTaskTarget.value}.`, 'success')
}

async function handleTaskModeChange(taskId: string, mode: 'inherit' | 'specific' | 'auto') {
  if (mode === 'inherit' || mode === 'auto') {
    await hub.setTaskModel(taskId, null, null, mode)
    return
  }
  const firstModel = hub.models[0]
  if (firstModel) {
    await hub.setTaskModel(taskId, firstModel.provider, firstModel.model_id, 'specific')
  } else {
    appStore.pushToast('Refresh the Model Explorer first to pick a specific model.', 'info')
  }
}

async function handleResetAllTasks() {
  for (const p of [...hub.taskPreferences]) {
    await hub.setTaskModel(p.task_id, null, null, 'inherit')
  }
  appStore.pushToast('All task preferences reset to default.', 'info')
}

async function handleSaveRouting() {
  savingRouting.value = true
  routingSavedMsg.value = null
  try {
    await hub.saveRoutingPreferences(routingForm.value)
    routingSavedMsg.value = 'Routing preferences saved.'
  } finally {
    savingRouting.value = false
  }
}

function formatPrice(val: number | null): string {
  if (val === null || val === undefined) return 'Unknown'
  if (val === 0) return '$0 / 1M'
  return `$${val.toFixed(4)} / 1M`
}

watch([filterProvider, filterFreeOnly, filterModality, filterCapability, sortBy], () => {
  currentPage.value = 1
  void runExplorerSearch()
})

watch(searchQuery, () => {
  if (searchDebounce) window.clearTimeout(searchDebounce)
  searchDebounce = window.setTimeout(() => {
    currentPage.value = 1
    void runExplorerSearch()
  }, 260)
})

watch(
  () => hub.routingPreferences,
  (val) => {
    routingForm.value = { ...val }
  },
  { deep: true },
)

onMounted(async () => {
  if (appStore.isAuthenticated) {
    await hub.loadAll()
    await runExplorerSearch()
  }
})
</script>

<template>
  <section class="ai-hub">
    <div v-if="!appStore.isAuthenticated" class="card guest-banner">
      <h2>AI &amp; Models Hub</h2>
      <p>Sign in to connect personal AI provider keys (Google AI, Anthropic, OpenRouter), explore models, and configure task routing.</p>
      <RouterLink to="/login" class="btn btn--primary btn--sm">Sign in to configure</RouterLink>
    </div>

    <template v-else>
      <nav class="hub-tabs" role="tablist" aria-label="AI and Models sections">
        <button
          v-for="tab in ([
            ['overview', 'Overview'],
            ['connections', 'Provider Connections'],
            ['explorer', 'Model Explorer'],
            ['tasks', 'Learning Task Models'],
            ['routing', 'Routing Preferences'],
            ['usage', 'Usage & Costs'],
          ] as Array<[HubTab, string]>)"
          :key="tab[0]"
          role="tab"
          :aria-selected="activeTab === tab[0]"
          class="hub-tab"
          :class="{ 'hub-tab--active': activeTab === tab[0] }"
          @click="activeTab = tab[0]"
        >
          {{ tab[1] }}
        </button>
      </nav>

      <!-- 1. OVERVIEW -->
      <div v-if="activeTab === 'overview'" class="hub-panel">
        <div class="stat-grid">
          <div class="card stat-card">
            <span class="stat-label">AI Mode</span>
            <strong class="stat-val">{{ connectedCount > 0 ? 'BYOK + BRIDGE' : 'BRIDGE-Managed' }}</strong>
            <span class="stat-sub">BYOK is optional — BRIDGE works out of the box.</span>
          </div>
          <div class="card stat-card">
            <span class="stat-label">Connected Providers</span>
            <strong class="stat-val">{{ connectedCount }} / 3</strong>
            <span class="stat-sub">Google AI, Anthropic, OpenRouter</span>
          </div>
          <div class="card stat-card">
            <span class="stat-label">Default Model</span>
            <strong class="stat-val">{{ hub.defaultPreference?.model_id || 'BRIDGE Default' }}</strong>
            <span class="stat-sub">{{ hub.defaultPreference?.provider_id || 'gemini (managed)' }}</span>
          </div>
          <div class="card stat-card">
            <span class="stat-label">Fallback Policy</span>
            <strong class="stat-val">{{ hub.routingPreferences.fallback_policy === 'byok_only' ? 'BYOK Only' : 'Disabled' }}</strong>
            <span class="stat-sub">{{ hub.taskPreferences.length }} task overrides active</span>
          </div>
        </div>

        <div v-if="connectedCount === 0" class="card first-time-card">
          <h3>Bring Your Own Key (Optional)</h3>
          <p>
            You can continue using BRIDGE-managed AI immediately without connecting any key.
            If you want to use your own Google AI, Anthropic, or OpenRouter account—including free OpenRouter tiers—connect a provider below.
          </p>
          <button type="button" class="btn btn--primary btn--sm" @click="activeTab = 'connections'">
            Manage Provider Connections
          </button>
        </div>
      </div>

      <!-- 2. PROVIDER CONNECTIONS -->
      <div v-if="activeTab === 'connections'" class="hub-panel">
        <div v-if="hub.hubStatus && (!hub.hubStatus.byok_enabled || !hub.hubStatus.encryption_configured)" class="card warn-card">
          <strong>BYOK Credential Storage Unavailable:</strong>
          <span>
            {{ !hub.hubStatus.byok_enabled ? 'BRIDGE_BYOK_ENABLED is false on this server.' : 'BRIDGE_AI_ENCRYPTION_MASTER_KEY is not configured.' }}
            BRIDGE-managed AI remains fully operational.
          </span>
        </div>

        <div class="provider-grid">
          <article v-for="p in providerCatalogMeta" :key="p.id" class="card provider-card">
            <div class="provider-head">
              <div>
                <h3>{{ p.name }}</h3>
                <p class="muted">{{ p.subtitle }}</p>
              </div>
              <span
                class="badge"
                :class="getConnection(p.id)?.status === 'connected' ? 'badge--ok' : 'badge--neutral'"
              >
                {{ getConnection(p.id)?.status || 'Not connected' }}
              </span>
            </div>

            <div v-if="getConnection(p.id)" class="provider-actions">
              <button type="button" class="btn btn--secondary btn--sm" @click="handleTestConnection(getConnection(p.id)!)">
                Test connection
              </button>
              <button type="button" class="btn btn--secondary btn--sm" @click="openConnectModal(p.id, getConnection(p.id))">
                Replace key
              </button>
              <button type="button" class="btn btn--danger btn--sm" @click="disconnectTarget = getConnection(p.id)!">
                Disconnect
              </button>
            </div>
            <div v-else class="provider-actions">
              <button type="button" class="btn btn--primary btn--sm" @click="openConnectModal(p.id)">
                Connect {{ p.name }}
              </button>
            </div>
          </article>
        </div>
      </div>

      <!-- 3. MODEL EXPLORER -->
      <div v-if="activeTab === 'explorer'" class="hub-panel">
        <div class="card explorer-toolbar">
          <input
            v-model="searchQuery"
            type="search"
            class="input"
            placeholder="Search by model name, ID, or organisation..."
            aria-label="Search models"
          />
          <select v-model="filterProvider" class="input" aria-label="Filter by provider">
            <option value="">All providers</option>
            <option value="gemini">Google AI</option>
            <option value="anthropic">Anthropic</option>
            <option value="openrouter">OpenRouter</option>
          </select>
          <select v-model="filterModality" class="input" aria-label="Filter by input modality">
            <option value="">All modalities</option>
            <option value="text">Text input</option>
            <option value="image">Image / Vision</option>
          </select>
          <select v-model="filterCapability" class="input" aria-label="Filter by capability">
            <option value="">All capabilities</option>
            <option value="structured_output">Structured output</option>
            <option value="tool_calling">Tool calling</option>
            <option value="vision">Vision</option>
          </select>
          <select v-model="sortBy" class="input" aria-label="Sort models">
            <option value="name">Sort: Name</option>
            <option value="provider">Sort: Provider</option>
            <option value="context">Sort: Context length</option>
            <option value="input_price">Sort: Lowest input price</option>
          </select>
          <label class="checkbox-pill">
            <input v-model="filterFreeOnly" type="checkbox" />
            <span>FREE only</span>
          </label>
          <button type="button" class="btn btn--secondary btn--sm" @click="handleRefreshModels">
            Refresh catalogue
          </button>
        </div>

        <p class="muted micro-note">
          FREE labels refer strictly to verified zero listed model-token pricing; provider rate limits and availability policies still apply.
        </p>

        <div v-if="hub.loadingModels" class="card">Loading models...</div>
        <div v-else-if="hub.models.length === 0" class="card">
          No models match your filters. Click <strong>Refresh catalogue</strong> to fetch live models from OpenRouter or your connected providers.
        </div>
        <div v-else class="model-grid">
          <article
            v-for="m in hub.models"
            :key="`${m.provider}:${m.model_id}`"
            class="card model-card"
            tabindex="0"
            @click="selectedModel = m; modelTestResult = null"
            @keydown.enter="selectedModel = m; modelTestResult = null"
          >
            <div class="model-top">
              <span class="badge badge--neutral">{{ m.provider }} · {{ m.model_organization }}</span>
              <span v-if="m.free_status === 'verified_zero_token_pricing'" class="badge badge--free">FREE</span>
            </div>
            <h4>{{ m.display_name }}</h4>
            <code class="model-id">{{ m.model_id }}</code>
            <div class="model-meta">
              <span>Context: {{ m.context_window ? m.context_window.toLocaleString() : 'Unknown' }}</span>
              <span>In: {{ formatPrice(m.pricing.input_per_million) }}</span>
              <span>Out: {{ formatPrice(m.pricing.output_per_million) }}</span>
            </div>
          </article>
        </div>
      </div>

      <!-- 4. LEARNING TASK MODELS -->
      <div v-if="activeTab === 'tasks'" class="hub-panel">
        <div class="section-bar">
          <p class="muted">Assign specific models or automatic compatible selection per BRIDGE learning activity.</p>
          <button type="button" class="btn btn--secondary btn--sm" @click="handleResetAllTasks">
            Reset all to default
          </button>
        </div>
        <div class="task-grid">
          <article v-for="t in hub.tasks" :key="t.task_id" class="card task-card">
            <div class="task-head">
              <div>
                <h4>{{ t.display_name }}</h4>
                <p class="muted">{{ t.description }}</p>
              </div>
              <span class="badge badge--neutral">
                {{ getTaskPref(t.task_id)?.selection_mode || 'inherit' }}
              </span>
            </div>
            <div class="task-controls">
              <select
                class="input"
                :value="getTaskPref(t.task_id)?.selection_mode || 'inherit'"
                @change="handleTaskModeChange(t.task_id, ($event.target as HTMLSelectElement).value as any)"
              >
                <option value="inherit">Inherit default model</option>
                <option value="auto">Automatic compatible selection</option>
                <option value="specific">Specific model</option>
              </select>
              <span v-if="getTaskPref(t.task_id)?.model_id" class="muted">
                {{ getTaskPref(t.task_id)?.provider_id }} / {{ getTaskPref(t.task_id)?.model_id }}
              </span>
            </div>
          </article>
        </div>
      </div>

      <!-- 5. ROUTING PREFERENCES -->
      <div v-if="activeTab === 'routing'" class="hub-panel">
        <div class="card routing-card">
          <h3>Routing &amp; Fallback Policy</h3>
          <div class="form-grid">
            <label class="field">
              <span>Default Routing Mode</span>
              <select v-model="routingForm.routing_mode" class="input">
                <option value="default">Use selected default model</option>
                <option value="auto">Automatically select compatible model</option>
              </select>
            </label>
            <label class="field">
              <span>Fallback Policy</span>
              <select v-model="routingForm.fallback_policy" class="input">
                <option value="none">No fallback (stop and explain failure)</option>
                <option value="byok_only">Other connected BYOK providers only</option>
              </select>
            </label>
            <label class="checkbox-pill">
              <input v-model="routingForm.prefer_free" type="checkbox" />
              <span>Prefer verified FREE models</span>
            </label>
            <label class="checkbox-pill">
              <input v-model="routingForm.allow_paid" type="checkbox" />
              <span>Allow paid BYOK models</span>
            </label>
          </div>
          <p class="muted micro-note">
            Enabling BYOK fallback allows another connected provider to process a failed request and bill that provider account. BRIDGE never silently switches BYOK requests to BRIDGE-managed paid credits.
          </p>
          <div class="btn-row">
            <button type="button" class="btn btn--primary btn--sm" :disabled="savingRouting" @click="handleSaveRouting">
              {{ savingRouting ? 'Saving...' : 'Save routing preferences' }}
            </button>
            <span v-if="routingSavedMsg" class="badge badge--ok">{{ routingSavedMsg }}</span>
          </div>
        </div>
      </div>

      <!-- 6. USAGE & COSTS -->
      <div v-if="activeTab === 'usage'" class="hub-panel">
        <div v-if="!hub.usageSummary || hub.usageSummary.total_requests === 0" class="card">
          <h3>No usage recorded yet</h3>
          <p class="muted">Run a model test or a BYOK learning operation to see token usage, latency, and cost sources here.</p>
        </div>
        <template v-else>
          <div class="stat-grid">
            <div class="card stat-card">
              <span class="stat-label">Total Requests</span>
              <strong class="stat-val">{{ hub.usageSummary.total_requests }}</strong>
              <span class="stat-sub">{{ hub.usageSummary.failed_requests }} failed · {{ hub.usageSummary.fallback_events }} fallbacks</span>
            </div>
            <div class="card stat-card">
              <span class="stat-label">Total Tokens</span>
              <strong class="stat-val">{{ (hub.usageSummary.total_input_tokens + hub.usageSummary.total_output_tokens).toLocaleString() }}</strong>
              <span class="stat-sub">In: {{ hub.usageSummary.total_input_tokens.toLocaleString() }} · Out: {{ hub.usageSummary.total_output_tokens.toLocaleString() }}</span>
            </div>
            <div class="card stat-card">
              <span class="stat-label">Estimated Cost</span>
              <strong class="stat-val">${{ hub.usageSummary.estimated_cost_usd.toFixed(5) }}</strong>
              <span class="stat-sub">Provider-reported: ${{ hub.usageSummary.provider_reported_cost_usd.toFixed(5) }}</span>
            </div>
          </div>

          <div class="card table-wrap">
            <table class="usage-table">
              <thead>
                <tr>
                  <th>Task</th>
                  <th>Provider / Model</th>
                  <th>Tokens</th>
                  <th>Cost Source</th>
                  <th>Status</th>
                </tr>
              </thead>
              <tbody>
                <tr v-for="ev in hub.usageEvents" :key="ev.id">
                  <td>{{ ev.task_id }}</td>
                  <td><code>{{ ev.provider_id }}/{{ ev.model_id }}</code></td>
                  <td>{{ ev.total_tokens ?? '—' }}</td>
                  <td>{{ ev.cost_source }}</td>
                  <td><span class="badge" :class="ev.status === 'succeeded' ? 'badge--ok' : 'badge--err'">{{ ev.status }}</span></td>
                </tr>
              </tbody>
            </table>
          </div>
        </template>
      </div>
    </template>

    <!-- CONNECT DIALOG -->
    <div v-if="connectDialogOpen" class="modal-backdrop" role="dialog" aria-modal="true" @click.self="closeConnectModal">
      <div class="card modal-card">
        <h3>{{ connectMode === 'replace' ? 'Replace API Key' : 'Connect Provider' }} ({{ connectProviderId }})</h3>
        <p class="muted">{{ providerCatalogMeta.find((x) => x.id === connectProviderId)?.keyHint }}</p>
        <p class="privacy-box">
          BRIDGE sends AI requests through its secure backend using this provider connection. Your uploaded learning content may be transmitted to the selected provider when required for an AI task. Provider usage may be billed separately under that provider's terms.
        </p>
        <div class="key-input-row">
          <input
            v-model="apiKeyInput"
            :type="showApiKey ? 'text' : 'password'"
            class="input"
            placeholder="Paste API key..."
            autocomplete="off"
          />
          <button type="button" class="btn btn--secondary btn--sm" @click="showApiKey = !showApiKey">
            {{ showApiKey ? 'Hide' : 'Show' }}
          </button>
        </div>
        <p v-if="keyFeedback" :class="keyFeedback.type === 'ok' ? 'text-ok' : 'text-err'">{{ keyFeedback.text }}</p>
        <div class="btn-row">
          <button type="button" class="btn btn--primary btn--sm" :disabled="submittingKey" @click="submitProviderKey">
            {{ submittingKey ? 'Validating...' : 'Save & Validate' }}
          </button>
          <button type="button" class="btn btn--secondary btn--sm" @click="closeConnectModal">Cancel</button>
        </div>
      </div>
    </div>

    <!-- DISCONNECT CONFIRM -->
    <div v-if="disconnectTarget" class="modal-backdrop" role="dialog" aria-modal="true" @click.self="disconnectTarget = null">
      <div class="card modal-card">
        <h3>Disconnect {{ disconnectTarget.display_name }}?</h3>
        <p class="muted">Encrypted credentials will be removed immediately. Your learning history and materials will remain intact.</p>
        <div class="btn-row">
          <button type="button" class="btn btn--danger btn--sm" @click="confirmDisconnect">Disconnect</button>
          <button type="button" class="btn btn--secondary btn--sm" @click="disconnectTarget = null">Cancel</button>
        </div>
      </div>
    </div>

    <!-- MODEL DETAIL DRAWER -->
    <div v-if="selectedModel" class="modal-backdrop" role="dialog" aria-modal="true" @click.self="selectedModel = null">
      <div class="card modal-card drawer-card">
        <div class="drawer-head">
          <div>
            <h3>{{ selectedModel.display_name }}</h3>
            <code>{{ selectedModel.provider }} / {{ selectedModel.model_id }}</code>
          </div>
          <button type="button" class="btn btn--secondary btn--sm" @click="selectedModel = null">Close</button>
        </div>
        <p v-if="selectedModel.description" class="muted">{{ selectedModel.description }}</p>
        <div class="kv-list">
          <div class="kv"><span>Organisation</span><strong>{{ selectedModel.model_organization }}</strong></div>
          <div class="kv"><span>Context Window</span><strong>{{ selectedModel.context_window?.toLocaleString() || 'Unknown' }}</strong></div>
          <div class="kv"><span>Modalities</span><strong>{{ selectedModel.input_modalities.join(', ') }} → {{ selectedModel.output_modalities.join(', ') }}</strong></div>
          <div class="kv"><span>Structured Output</span><strong>{{ selectedModel.capabilities.structured_output }}</strong></div>
          <div class="kv"><span>Input / Output Price</span><strong>{{ formatPrice(selectedModel.pricing.input_per_million) }} · {{ formatPrice(selectedModel.pricing.output_per_million) }}</strong></div>
        </div>
        <div class="drawer-actions">
          <button type="button" class="btn btn--secondary btn--sm" :disabled="testingModel" @click="handleTestModel(selectedModel)">
            {{ testingModel ? 'Testing...' : 'Test model' }}
          </button>
          <button type="button" class="btn btn--primary btn--sm" @click="handleSetDefault(selectedModel)">
            Set as default
          </button>
          <select v-model="assignTaskTarget" class="input">
            <option v-for="t in hub.tasks" :key="t.task_id" :value="t.task_id">{{ t.display_name }}</option>
          </select>
          <button type="button" class="btn btn--secondary btn--sm" @click="handleAssignTask(selectedModel)">
            Assign to task
          </button>
        </div>
        <div v-if="modelTestResult" class="test-result">
          <strong>{{ modelTestResult.generation_succeeded ? 'Test generation succeeded' : 'Test failed' }}</strong>
          <span v-if="modelTestResult.generation_succeeded">
            ({{ modelTestResult.latency_ms }} ms) — "{{ modelTestResult.sample_output }}"
          </span>
          <span v-else class="text-err">{{ modelTestResult.error }}</span>
        </div>
      </div>
    </div>
  </section>
</template>

<style scoped>
.ai-hub { display: flex; flex-direction: column; gap: var(--space-5); }
.hub-tabs { display: flex; gap: var(--space-2); overflow-x: auto; padding-bottom: var(--space-1); }
.hub-tab {
  min-height: 44px;
  padding: 0.5rem 0.9rem;
  border-radius: var(--radius-md);
  border: 1px solid var(--color-border);
  background: var(--color-surface);
  color: var(--color-text-muted);
  font-size: var(--text-sm);
  font-weight: 500;
  white-space: nowrap;
  cursor: pointer;
}
.hub-tab--active {
  background: var(--color-primary);
  color: #fff;
  border-color: var(--color-primary);
}
.stat-grid, .provider-grid, .model-grid, .task-grid {
  display: grid;
  grid-template-columns: repeat(auto-fit, minmax(260px, 1fr));
  gap: var(--space-4);
}
.stat-card { display: flex; flex-direction: column; gap: 0.25rem; }
.stat-label { font-size: var(--text-xs); color: var(--color-text-muted); text-transform: uppercase; }
.stat-val { font-size: var(--text-lg); word-break: break-word; }
.stat-sub, .muted { font-size: var(--text-sm); color: var(--color-text-muted); }
.micro-note { font-size: var(--text-xs); margin: 0; }
.provider-head, .task-head, .drawer-head, .section-bar {
  display: flex;
  justify-content: space-between;
  align-items: flex-start;
  gap: var(--space-3);
}
.provider-actions, .btn-row, .drawer-actions {
  display: flex;
  flex-wrap: wrap;
  gap: var(--space-2);
  margin-top: var(--space-3);
}
.explorer-toolbar {
  display: grid;
  grid-template-columns: repeat(auto-fit, minmax(160px, 1fr));
  gap: var(--space-3);
  align-items: center;
}
.model-card { cursor: pointer; display: flex; flex-direction: column; gap: 0.4rem; }
.model-card h4, .task-card h4, .provider-card h3 { margin: 0; font-size: var(--text-base); }
.model-id { font-size: var(--text-xs); color: var(--color-text-muted); word-break: break-all; }
.model-top, .model-meta { display: flex; flex-wrap: wrap; justify-content: space-between; gap: 0.4rem; font-size: var(--text-xs); }
.badge--free { background: #15803d; color: #fff; }
.badge--neutral { background: var(--color-surface-muted, #eef1ee); color: var(--color-text); }
.checkbox-pill { display: inline-flex; align-items: center; gap: 0.4rem; font-size: var(--text-sm); min-height: 44px; }
.form-grid { display: grid; grid-template-columns: repeat(auto-fit, minmax(220px, 1fr)); gap: var(--space-4); margin: var(--space-4) 0; }
.field { display: flex; flex-direction: column; gap: 0.35rem; font-size: var(--text-sm); }
.table-wrap { overflow-x: auto; }
.usage-table { width: 100%; border-collapse: collapse; font-size: var(--text-sm); }
.usage-table th, .usage-table td { text-align: left; padding: 0.6rem; border-bottom: 1px solid var(--color-border); }
.modal-backdrop {
  position: fixed; inset: 0; background: rgba(0, 0, 0, 0.5);
  display: flex; align-items: center; justify-content: center; padding: var(--space-4); z-index: 60;
}
.modal-card { width: 100%; max-width: 540px; max-height: 90vh; overflow-y: auto; display: flex; flex-direction: column; gap: var(--space-3); }
.privacy-box { font-size: var(--text-xs); padding: var(--space-3); border-radius: var(--radius-md); background: var(--color-surface-muted, #f3f5f3); margin: 0; }
.key-input-row { display: flex; gap: var(--space-2); }
.text-ok { color: #15803d; font-size: var(--text-sm); margin: 0; }
.text-err { color: #b91c1c; font-size: var(--text-sm); margin: 0; }
.warn-card { border-left: 4px solid #d97706; margin-bottom: var(--space-4); }
</style>
