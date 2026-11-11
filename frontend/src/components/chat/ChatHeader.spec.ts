import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { enableAutoUnmount, mount } from '@vue/test-utils'
import { createPinia, setActivePinia } from 'pinia'
import { nextTick } from 'vue'
import ChatHeader from './ChatHeader.vue'
import { useSessionStore } from '../../stores/session/session'

type ModelInfoResponse = {
  ok: boolean
  json: () => Promise<unknown>
}

const fetchMock = vi.fn<() => Promise<ModelInfoResponse>>()
const metrics = {
  input_tokens: 12,
  output_tokens: 8,
  cache_read_tokens: 4,
  total_tokens: 20,
}

describe('ChatHeader', () => {
  enableAutoUnmount(afterEach)

  beforeEach(() => {
    setActivePinia(createPinia())
    vi.clearAllMocks()
    vi.unstubAllEnvs()
    vi.stubEnv('VITE_API_URL', '')
    vi.stubGlobal('fetch', fetchMock)
    fetchMock.mockResolvedValue({
      ok: true,
      json: async () => ({
        models: [{ id: 'test-model', context_size: 8192 }],
        active_model: 'test-model',
      }),
    })
  })

  it('renders the existing header presentation and loaded metadata', async () => {
    const wrapper = mount(ChatHeader, {
      props: { metrics, navigationLocked: false },
    })
    await vi.waitFor(() => expect(wrapper.text()).toContain('Model: test-model'))

    expect(wrapper.get('[data-slot="card-title"]').text()).toContain('Signal console')
    expect(wrapper.get('[aria-label="Chat metadata"]').text()).toContain('Context: 8192')
    expect(wrapper.text()).toContain('Local agent')
    expect(wrapper.get('[aria-label="Start a new chat"]')).toBeTruthy()
    expect(wrapper.text()).toContain('Input: 12')
    expect(wrapper.text()).toContain('Total: 20')
  })

  it.each([
    ['rejected fetch', () => fetchMock.mockRejectedValueOnce(new Error('offline'))],
    [
      'non-OK response',
      () => fetchMock.mockResolvedValueOnce({ ok: false, json: async () => ({}) }),
    ],
    [
      'malformed JSON',
      () =>
        fetchMock.mockResolvedValueOnce({
          ok: true,
          json: async () => Promise.reject(new Error()),
        }),
    ],
    [
      'invalid fields',
      () =>
        fetchMock.mockResolvedValueOnce({
          ok: true,
          json: async () => ({ models: [{ id: 42, context_size: 0 }] }),
        }),
    ],
    [
      'missing models',
      () => fetchMock.mockResolvedValueOnce({ ok: true, json: async () => ({}) }),
    ],
    [
      'empty model list',
      () => fetchMock.mockResolvedValueOnce({ ok: true, json: async () => ({ models: [] }) }),
    ],
    [
      'non-array model list',
      () => fetchMock.mockResolvedValueOnce({ ok: true, json: async () => ({ models: 'nope' }) }),
    ],
  ])('uses safe fallbacks after %s without retrying', async (_case, configure) => {
    configure()
    const wrapper = mount(ChatHeader, {
      props: { metrics, navigationLocked: false },
    })
    await vi.waitFor(() => expect(fetchMock).toHaveBeenCalledTimes(1))
    await new Promise((resolve) => setTimeout(resolve, 0))

    expect(wrapper.get('[aria-label="Chat metadata"]').text()).toContain('Model: Unavailable')
    expect(wrapper.text()).toContain('Context: Unavailable')
    expect(wrapper.findAll('button').some((button) => button.text().includes('Retry'))).toBe(false)
    expect(fetchMock).toHaveBeenCalledTimes(1)
  })

  it('keeps valid metadata independently when another value is invalid', async () => {
    fetchMock.mockResolvedValueOnce({
      ok: true,
      json: async () => ({
        models: [{ id: 'valid-model', context_size: -1 }],
        active_model: 'valid-model',
      }),
    })
    const wrapper = mount(ChatHeader, {
      props: { metrics, navigationLocked: false },
    })
    await vi.waitFor(() => expect(wrapper.text()).toContain('Model: valid-model'))

    expect(wrapper.text()).toContain('Context: Unavailable')
  })

  it('shows the active session model and its catalog context', async () => {
    const store = useSessionStore()
    const session = store.createSession()
    await store.updateSession({ ...session, model: 'model-b' })
    fetchMock.mockResolvedValue({
      ok: true,
      json: async () => ({
        models: [
          { id: 'model-a', context_size: 8192 },
          { id: 'model-b', context_size: 4096 },
        ],
        active_model: 'model-a',
      }),
    })

    const wrapper = mount(ChatHeader, { props: { metrics, navigationLocked: false } })
    await vi.waitFor(() => expect(wrapper.text()).toContain('Context: 4096'))

    expect(wrapper.text()).toContain('Model: model-b')
  })

  it('follows the active session when switching sessions', async () => {
    const store = useSessionStore()
    const first = store.createSession()
    const second = store.createSession()
    await store.updateSession({ ...first, model: 'model-a' })
    await store.updateSession({ ...second, model: 'model-b' })
    fetchMock.mockResolvedValue({
      ok: true,
      json: async () => ({
        models: [
          { id: 'model-a', context_size: 8192 },
          { id: 'model-b', context_size: 4096 },
        ],
        active_model: 'model-a',
      }),
    })

    const wrapper = mount(ChatHeader, { props: { metrics, navigationLocked: false } })
    await vi.waitFor(() => expect(wrapper.text()).toContain('Context: 4096'))
    expect(wrapper.text()).toContain('Model: model-b')

    store.selectSession(first.id)
    await vi.waitFor(() => expect(wrapper.text()).toContain('Context: 8192'))
    expect(wrapper.text()).toContain('Model: model-a')
  })

  it('falls back to the server default when the session model is cleared', async () => {
    const store = useSessionStore()
    const session = store.createSession()
    await store.updateSession({ ...session, model: 'model-b' })
    fetchMock.mockResolvedValue({
      ok: true,
      json: async () => ({
        models: [
          { id: 'model-a', context_size: 8192 },
          { id: 'model-b', context_size: 4096 },
        ],
        active_model: 'model-a',
      }),
    })

    const wrapper = mount(ChatHeader, { props: { metrics, navigationLocked: false } })
    await vi.waitFor(() => expect(wrapper.text()).toContain('Model: model-b'))

    await store.updateSession({ ...session, model: undefined })
    await vi.waitFor(() => expect(wrapper.text()).toContain('Model: model-a'))
    expect(wrapper.text()).toContain('Context: 8192')
  })

  it('shows a session model the catalog does not list with an unavailable context', async () => {
    const store = useSessionStore()
    const session = store.createSession()
    await store.updateSession({ ...session, model: 'gone-model' })

    const wrapper = mount(ChatHeader, { props: { metrics, navigationLocked: false } })
    await vi.waitFor(() => expect(fetchMock).toHaveBeenCalledTimes(1))
    await nextTick()

    expect(wrapper.text()).toContain('Model: gone-model')
    expect(wrapper.text()).toContain('Context: Unavailable')
  })

  it('keeps the session model with an unavailable context when the catalog fetch fails', async () => {
    const store = useSessionStore()
    const session = store.createSession()
    await store.updateSession({ ...session, model: 'model-x' })
    fetchMock.mockRejectedValueOnce(new Error('offline'))

    const wrapper = mount(ChatHeader, { props: { metrics, navigationLocked: false } })
    await vi.waitFor(() => expect(fetchMock).toHaveBeenCalledTimes(1))
    await nextTick()

    expect(wrapper.text()).toContain('Model: model-x')
    expect(wrapper.text()).toContain('Context: Unavailable')
  })

  it.each(['', ' https://api.example/// '])(
    'normalizes API origin %j and makes only the initial request',
    async (origin) => {
      vi.stubEnv('VITE_API_URL', origin)
      mount(ChatHeader, { props: { metrics, navigationLocked: false } })
      await vi.waitFor(() => expect(fetchMock).toHaveBeenCalledTimes(1))

      expect(fetchMock).toHaveBeenCalledWith(
        origin.trim() ? 'https://api.example/api/models-info' : '/api/models-info',
      )
    },
  )

  it('emits new-chat only when its action is enabled', async () => {
    const wrapper = mount(ChatHeader, {
      props: { metrics, navigationLocked: false },
    })
    await wrapper.get('[aria-label="Start a new chat"]').trigger('click')
    expect(wrapper.emitted('new-chat')).toEqual([[]])

    const locked = mount(ChatHeader, {
      props: { metrics, navigationLocked: true },
    })
    expect(locked.get('[aria-label="Start a new chat"]').attributes('disabled')).toBeDefined()
    await locked.get('[aria-label="Start a new chat"]').trigger('click')
    expect(locked.emitted('new-chat')).toBeUndefined()
  })
})
