import { createPinia, setActivePinia } from 'pinia'
import { mount } from '@vue/test-utils'
import { beforeEach, describe, expect, it, vi } from 'vitest'
import AIModelHubSection from '@/components/ai-hub/AIModelHubSection.vue'
import { useAppStore } from '@/stores/app'

describe('AIModelHubSection', () => {
  beforeEach(() => {
    setActivePinia(createPinia())
  })

  it('shows optional BYOK sign-in prompt when unauthenticated', () => {
    const wrapper = mount(AIModelHubSection, {
      global: { stubs: { RouterLink: { template: '<a><slot /></a>' } } },
    })
    expect(wrapper.text()).toContain('AI & Models Hub')
    expect(wrapper.text()).toContain('Google AI, Anthropic, OpenRouter')
  })

  it('renders all 6 AI & Models tabs when authenticated and loads hub data', async () => {
    const fetchMock = vi.fn(async (url: string) => {
      const u = String(url)
      if (u.endsWith('/ai/hub-status')) {
        return new Response(JSON.stringify({ byok_enabled: true, encryption_configured: true, connected_count: 0, bridge_managed_available: true }), { status: 200 })
      }
      if (u.endsWith('/ai/connections')) return new Response('[]', { status: 200 })
      if (u.endsWith('/ai/preferences')) return new Response(JSON.stringify({ default_preference: null, task_preferences: [] }), { status: 200 })
      if (u.endsWith('/ai/tasks')) return new Response('[]', { status: 200 })
      if (u.endsWith('/ai/routing/preferences')) {
        return new Response(JSON.stringify({ routing_mode: 'default', fallback_policy: 'none', provider_priority: ['gemini', 'anthropic', 'openrouter'], prefer_free: true, allow_paid: true, unknown_price_policy: 'allow', max_estimated_cost_usd: null, automatic_selection_enabled: false }), { status: 200 })
      }
      if (u.endsWith('/ai/usage/summary')) {
        return new Response(JSON.stringify({ total_requests: 0, failed_requests: 0, fallback_events: 0, total_input_tokens: 0, total_output_tokens: 0, estimated_cost_usd: 0, provider_reported_cost_usd: 0 }), { status: 200 })
      }
      if (u.includes('/ai/usage/events')) return new Response('[]', { status: 200 })
      if (u.includes('/ai/models')) return new Response(JSON.stringify({ items: [], total: 0, page: 1, page_size: 24 }), { status: 200 })
      return new Response('{}', { status: 200 })
    })
    vi.stubGlobal('fetch', fetchMock)

    const app = useAppStore()
    app.token = 'fake-jwt'
    app.user = { user_id: 'u1', email: 'student@bridge.edu', display_name: 'Student', account_status: 'active' }

    const wrapper = mount(AIModelHubSection, {
      global: { stubs: { RouterLink: { template: '<a><slot /></a>' } } },
    })
    await new Promise((r) => setTimeout(r, 20))
    expect(wrapper.text()).toContain('Overview')
    expect(wrapper.text()).toContain('Provider Connections')
    expect(wrapper.text()).toContain('Model Explorer')
    expect(wrapper.text()).toContain('Learning Task Models')
    expect(wrapper.text()).toContain('Routing Preferences')
    expect(wrapper.text()).toContain('Usage & Costs')
    expect(wrapper.text()).toContain('Bring Your Own Key (Optional)')
    vi.unstubAllGlobals()
  })
})
