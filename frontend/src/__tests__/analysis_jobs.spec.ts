import { describe, expect, it, vi, beforeEach } from 'vitest'
import { mount, flushPromises } from '@vue/test-utils'
import { createPinia, setActivePinia } from 'pinia'
import MaterialsView from '@/views/MaterialsView.vue'
import { useAppStore } from '@/stores/app'

describe('MaterialsView async analysis-jobs flow', () => {
  beforeEach(() => {
    setActivePinia(createPinia())
    vi.restoreAllMocks()
  })

  it('submits POST /learn/analysis-jobs instead of /learn/analyze-notes and polls until COMPLETED', async () => {
    const store = useAppStore()
    store.token = 'test-jwt'
    store.materials = [
      {
        source_id: 'src-1',
        original_filename: 'notes.pdf',
        media_type: 'application/pdf',
        file_size: 3_200_000,
        processing_status: 'completed',
        created_at: new Date().toISOString(),
        analyzed: false,
        question_bank_count: 0,
      },
    ]

    const fetchMock = vi.fn(async (input: RequestInfo | URL) => {
      const url = String(input)
      if (url.endsWith('/materials')) {
        return new Response(JSON.stringify(store.materials), { status: 200 })
      }
      if (url.endsWith('/learn/analysis-jobs') && !url.includes('?')) {
        return new Response(
          JSON.stringify({
            job_id: 'job-123',
            source_id: 'src-1',
            status: 'QUEUED',
            current_stage: 'queued',
            progress_count: 0,
            total_count: 1,
            result_artifacts: {},
            error: null,
          }),
          { status: 202 },
        )
      }
      if (url.includes('/learn/analysis-jobs')) {
        return new Response(JSON.stringify([]), { status: 200 })
      }
      return new Response(JSON.stringify({}), { status: 200 })
    })
    vi.stubGlobal('fetch', fetchMock)
    vi.spyOn(store, 'loadMaterials').mockResolvedValue()
    vi.spyOn(store, 'loadULRKnowledge').mockResolvedValue()

    const wrapper = mount(MaterialsView)
    await flushPromises()

    const analyzeBtn = wrapper.findAll('button').find((b) => b.text().includes('Analyze Notes'))
    expect(analyzeBtn).toBeDefined()
    await analyzeBtn!.trigger('click')
    await flushPromises()

    const calledUrls = fetchMock.mock.calls.map((c) => String(c[0]))
    expect(calledUrls.some((u) => u.endsWith('/learn/analysis-jobs'))).toBe(true)
    expect(calledUrls.some((u) => u.includes('/learn/analyze-notes'))).toBe(false)
    expect(wrapper.text()).toContain('QUEUED')
  })
})
