import { createPinia, setActivePinia } from 'pinia'
import { mount } from '@vue/test-utils'
import { beforeEach, describe, expect, it, vi } from 'vitest'
import MaterialsView from '@/views/MaterialsView.vue'
import { useAppStore } from '@/stores/app'

describe('MaterialsView async durable analysis jobs', () => {
  beforeEach(() => {
    setActivePinia(createPinia())
  })

  it('restores active job progress on mount and offers retry on partial/failed jobs', async () => {
    const fetchMock = vi.fn(async (url: string) => {
      const u = String(url)
      if (u.endsWith('/materials')) {
        return new Response(
          JSON.stringify([
            {
              source_id: 'src-1',
              original_filename: 'Ch 5 Mixtures.pdf',
              media_type: 'application/pdf',
              file_size: 4096,
              processing_status: 'processed',
              created_at: new Date().toISOString(),
              analyzed: false,
              question_bank_count: 0,
              formula_count: 0,
              concept_count: 0,
            },
          ]),
          { status: 200 },
        )
      }
      if (u.endsWith('/learn/analysis-jobs')) {
        return new Response(
          JSON.stringify([
            {
              job_id: 'job-1',
              source_id: 'src-1',
              operation_type: 'analyze_notes',
              status: 'PARTIAL',
              current_stage: 'partial_completed',
              progress_count: 3,
              total_units: 4,
              coverage_manifest: { total_sections: 4, processed_sections: 3, failed_sections: 1 },
              result_artifacts: {},
              error_category: null,
              safe_error_message: '1 section failed.',
              retry_count: 0,
              created_at: new Date().toISOString(),
              updated_at: new Date().toISOString(),
              completed_at: null,
            },
          ]),
          { status: 200 },
        )
      }
      return new Response('[]', { status: 200 })
    })
    vi.stubGlobal('fetch', fetchMock)

    const store = useAppStore()
    store.token = 'jwt-token'
    const wrapper = mount(MaterialsView)
    await new Promise((r) => setTimeout(r, 30))

    expect(wrapper.text()).toContain('Ch 5 Mixtures.pdf')
    expect(wrapper.text()).toContain('Retry Job')
    vi.unstubAllGlobals()
  })
})
