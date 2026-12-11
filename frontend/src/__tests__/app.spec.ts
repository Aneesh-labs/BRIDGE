import { describe, expect, it } from 'vitest'
import { mount } from '@vue/test-utils'
import { createPinia } from 'pinia'
import { createRouter, createMemoryHistory } from 'vue-router'
import { routes } from '@/router'
import { getApiBaseUrl } from '@/services/api'
import KatexFormula from '@/components/KatexFormula.vue'
import DashboardView from '@/views/DashboardView.vue'

describe('Stage 5.2 Frontend Experience', () => {
  it('defines all required routes including /explore', () => {
    const paths = routes.map((r) => r.path)
    expect(paths).toEqual([
      '/',
      '/login',
      '/register',
      '/materials',
      '/library',
      '/explore',
      '/practice',
      '/revision',
      '/settings',
    ])
  })

  it('provides production Render API base URL fallback', () => {
    expect(getApiBaseUrl()).toContain('https://bridge-1-dsz5.onrender.com/api/v1')
  })

  it('renders KaTeX formula markup', () => {
    const wrapper = mount(KatexFormula, {
      props: { expression: 'E = mc^2', displayMode: true },
    })
    expect(wrapper.find('.katex').exists()).toBe(true)
    expect(wrapper.find('.katex-wrapper--display').exists()).toBe(true)
  })

  it('renders DashboardView with BRIDGE tagline and honest empty states', async () => {
    const router = createRouter({ history: createMemoryHistory(), routes })
    await router.push('/')
    await router.isReady()

    const wrapper = mount(DashboardView, {
      global: {
        plugins: [createPinia(), router],
      },
    })
    expect(wrapper.text()).toContain('Your knowledge. Reconstructed for understanding.')
    expect(wrapper.text()).toContain('Knowledge Library')
    expect(wrapper.text()).toContain('Practice & Revision')
    expect(wrapper.text()).toContain('No activity yet')
  })
})
