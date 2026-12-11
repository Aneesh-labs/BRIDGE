import { describe, expect, it } from 'vitest'
import { mount } from '@vue/test-utils'
import { createPinia } from 'pinia'
import { routes } from '@/router'
import { getApiBaseUrl } from '@/services/api'
import PlaceholderPage from '@/components/PlaceholderPage.vue'

describe('Stage 5.1 Frontend Foundation', () => {
  it('defines all 8 required routes', () => {
    const paths = routes.map((r) => r.path)
    expect(paths).toEqual([
      '/',
      '/login',
      '/register',
      '/materials',
      '/library',
      '/practice',
      '/revision',
      '/settings',
    ])
  })

  it('provides production Render API base URL fallback', () => {
    expect(getApiBaseUrl()).toContain('https://bridge-1-dsz5.onrender.com/api/v1')
  })

  it('renders PlaceholderPage with Stage 5.1 badge', () => {
    const wrapper = mount(PlaceholderPage, {
      global: { plugins: [createPinia()] },
      props: {
        title: 'Materials',
        description: 'Upload study materials.',
        stageNote: 'Stage 5.2',
      },
    })
    expect(wrapper.text()).toContain('Materials')
    expect(wrapper.text()).toContain('Stage 5.1 Foundation')
  })
})
