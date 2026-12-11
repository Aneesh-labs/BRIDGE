import { beforeEach, describe, expect, it, vi } from 'vitest'
import { createPinia, setActivePinia } from 'pinia'
import { createMemoryHistory } from 'vue-router'
import { mount } from '@vue/test-utils'
import { createAppRouter } from '@/router'
import { useAppStore } from '@/stores/app'
import MaterialsView from '@/views/MaterialsView.vue'

function jsonResponse(body: unknown, status = 200): Response {
  return new Response(JSON.stringify(body), {
    status,
    headers: { 'Content-Type': 'application/json' },
  })
}

describe('Stage 5.3 Auth, Session, Route Guards & Material Ingestion', () => {
  beforeEach(() => {
    localStorage.clear()
    setActivePinia(createPinia())
    vi.restoreAllMocks()
  })

  it('registers a user, persists token, and handles duplicate email 409', async () => {
    const fetchMock = vi
      .fn()
      .mockResolvedValueOnce(
        jsonResponse(
          {
            access_token: 'jwt-reg-token',
            token_type: 'bearer',
            user_id: 'u-1',
            email: 'aneesh@bridge.edu',
            display_name: 'Aneesh',
          },
          201,
        ),
      )
      .mockResolvedValueOnce(
        jsonResponse({
          user_id: 'u-1',
          email: 'aneesh@bridge.edu',
          display_name: 'Aneesh',
          account_status: 'active',
        }),
      )
      .mockResolvedValueOnce(jsonResponse([]))
      .mockResolvedValueOnce(
        jsonResponse(
          {
            error_code: 'EMAIL_ALREADY_REGISTERED',
            message: 'An account with this email already exists.',
          },
          409,
        ),
      )

    vi.stubGlobal('fetch', fetchMock)
    const store = useAppStore()

    const ok = await store.register('aneesh@bridge.edu', 'Aneesh', 'StrongPass123!')
    expect(ok).toBe(true)
    expect(store.token).toBe('jwt-reg-token')
    expect(localStorage.getItem('bridge_access_token')).toBe('jwt-reg-token')
    expect(store.user?.display_name).toBe('Aneesh')

    const dupOk = await store.register('aneesh@bridge.edu', 'Aneesh', 'StrongPass123!')
    expect(dupOk).toBe(false)
    expect(store.authError).toContain('already exists')
  })

  it('logs in, restores session on refresh, clears on 401 expiry, and logs out', async () => {
    const fetchMock = vi
      .fn()
      .mockResolvedValueOnce(
        jsonResponse({
          access_token: 'jwt-login-token',
          token_type: 'bearer',
          user_id: 'u-2',
          email: 'learner@bridge.edu',
          display_name: 'Learner',
        }),
      )
      .mockResolvedValueOnce(
        jsonResponse({
          user_id: 'u-2',
          email: 'learner@bridge.edu',
          display_name: 'Learner',
          account_status: 'active',
        }),
      )
      .mockResolvedValueOnce(
        jsonResponse([
          {
            source_id: 'src-1',
            original_filename: 'entropy.pdf',
            media_type: 'application/pdf',
            file_size: 4096,
            processing_status: 'processed',
            created_at: '2026-12-11T10:00:00Z',
          },
        ]),
      )

    vi.stubGlobal('fetch', fetchMock)
    const store = useAppStore()

    expect(await store.login('learner@bridge.edu', 'StrongPass123!')).toBe(true)
    expect(store.materials).toHaveLength(1)

    // Simulate page refresh with fresh Pinia instance
    setActivePinia(createPinia())
    const refreshedStore = useAppStore()
    fetchMock
      .mockResolvedValueOnce(
        jsonResponse({
          user_id: 'u-2',
          email: 'learner@bridge.edu',
          display_name: 'Learner',
          account_status: 'active',
        }),
      )
      .mockResolvedValueOnce(jsonResponse([]))

    await refreshedStore.initSession()
    expect(refreshedStore.isAuthenticated).toBe(true)
    expect(refreshedStore.user?.email).toBe('learner@bridge.edu')

    // Simulate 401 on protected call -> clears expired session
    fetchMock.mockResolvedValueOnce(
      jsonResponse({ error_code: 'INVALID_TOKEN', message: 'Expired token' }, 401),
    )
    await refreshedStore.loadMaterials()
    expect(refreshedStore.isAuthenticated).toBe(false)
    expect(localStorage.getItem('bridge_access_token')).toBeNull()

    // Logout clears state cleanly
    refreshedStore.logout(false)
    expect(refreshedStore.token).toBeNull()
  })

  it('protects /materials when unauthenticated and redirects guests to /login', async () => {
    const router = createAppRouter(createMemoryHistory())
    await router.push('/materials')
    await router.isReady()

    expect(router.currentRoute.value.path).toBe('/login')
    expect(router.currentRoute.value.query.redirect).toBe('/materials')
  })

  it('uploads multipart material with Bearer token and validates file extension on MaterialsView', async () => {
    localStorage.setItem('bridge_access_token', 'jwt-upload-token')
    const fetchMock = vi
      .fn()
      .mockResolvedValueOnce(jsonResponse([])) // initial loadMaterials
      .mockResolvedValueOnce(
        jsonResponse({
          source_id: 'src-99',
          artifact_id: 'art-99',
          original_filename: 'thermo.txt',
          processing_status: 'processed',
          segment_count: 4,
          warnings: [],
        }),
      )
      .mockResolvedValueOnce(
        jsonResponse({
          source_id: 'src-99',
          original_filename: 'thermo.txt',
          media_type: 'text/plain',
          file_size: 120,
          processing_status: 'processed',
          created_at: '2026-12-11T12:00:00Z',
        }),
      )

    vi.stubGlobal('fetch', fetchMock)
    const store = useAppStore()
    const wrapper = mount(MaterialsView, {
      global: { plugins: [] },
    })

    // Reject unsupported extension client-side
    const badFile = new File(['MZ'], 'bad.exe', { type: 'application/octet-stream' })
    const input = wrapper.find('input[type="file"]')
    Object.defineProperty(input.element, 'files', { value: [badFile], configurable: true })
    await input.trigger('change')
    expect(wrapper.text()).toContain('Unsupported file type')

    // Upload valid .txt file
    const goodFile = new File(['Entropy measures uncertainty.'], 'thermo.txt', {
      type: 'text/plain',
    })
    const uploaded = await store.uploadNewMaterial(goodFile)
    expect(uploaded?.source_id).toBe('src-99')
    expect(uploaded?.segment_count).toBe(4)

    const uploadCall = fetchMock.mock.calls[1]
    expect(String(uploadCall[0])).toContain('/materials/upload')
    const headers = uploadCall[1]?.headers as Headers
    expect(headers.get('Authorization')).toBe('Bearer jwt-upload-token')
    expect(uploadCall[1]?.body).toBeInstanceOf(FormData)
  })
})
