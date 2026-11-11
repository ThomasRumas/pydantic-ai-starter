import { afterEach, describe, it, expect, vi, beforeEach } from 'vitest'
import { enableAutoUnmount, mount } from '@vue/test-utils'
import { nextTick, ref } from 'vue'
import { createPinia, setActivePinia } from 'pinia'
import App from '../App.vue'
import { useSessionStore } from '../stores/session/session'

const sendMessage = vi
  .fn<(message: { text: string }) => Promise<void>>()
  .mockResolvedValue(undefined)
const stop = vi.fn<() => void>()
const regenerate = vi.fn<() => Promise<void>>().mockResolvedValue(undefined)
const clearError = vi.fn<() => void>()
let transportOptions: {
  api?: string
  onData?: (data: { type: string; data?: unknown }) => void
  prepareSendMessagesRequest?: (request: {
    id: string
    messages: TestMessage[]
    trigger: string
    messageId: string
  }) => { body: unknown }
} = {}
let chatOptions: { onData?: (data: { type: string; data?: unknown }) => void } = {}
type TestMessage = {
  id: string
  role: 'user' | 'assistant'
  parts: Array<{
    type: string
    text?: string
    id?: string
    providerMetadata?: unknown
    state?: string
    toolName?: string
    errorText?: string
  }>
}
const chatState = {
  messages: ref<TestMessage[]>([]),
  status: ref<'ready' | 'submitted' | 'streaming' | 'error'>('ready'),
  error: ref<Error | undefined>(),
}
type ModelInfoResponse = {
  ok: boolean
  json: () => Promise<unknown>
}
const fetchMock = vi.fn<() => Promise<ModelInfoResponse>>()

vi.mock('ai', () => ({
  DefaultChatTransport: class {
    constructor(options: unknown) {
      transportOptions = options as { api?: string }
      Object.assign(this, options)
    }
  },
}))

vi.mock('@ai-sdk/vue', () => ({
  Chat: class {
    get messages() {
      return chatState.messages.value
    }
    set messages(value: TestMessage[]) {
      chatState.messages.value = value
    }
    get status() {
      return chatState.status.value
    }
    get error() {
      return chatState.error.value
    }
    sendMessage = sendMessage
    stop = stop
    regenerate = regenerate
    clearError = clearError
    constructor(options: unknown) {
      chatOptions = options as typeof chatOptions
    }
  },
}))

describe('App', () => {
  enableAutoUnmount(afterEach)

  beforeEach(() => {
    setActivePinia(createPinia())
    vi.unstubAllEnvs()
    vi.stubEnv('VITE_API_URL', '')
    chatState.messages.value = []
    chatState.status.value = 'ready'
    chatState.error.value = undefined
    transportOptions = {}
    chatOptions = {}
    vi.clearAllMocks()
    fetchMock.mockResolvedValue({
      ok: true,
      json: async () => ({
        models: [{ id: 'test-model', context_size: 8192 }],
        active_model: 'test-model',
      }),
    })
    vi.stubGlobal('fetch', fetchMock)
  })

  it('renders the responsive console instead of the starter screen', () => {
    const wrapper = mount(App)
    expect(wrapper.get('[aria-label="AI chat console"]')).toBeTruthy()
    expect(wrapper.get('[data-slot="card-title"]').text()).toContain('Signal')
    expect(wrapper.get('textarea').attributes('placeholder')).toBe('Message Signal...')
    expect(wrapper.text()).not.toContain('You did it!')
  })

  it('renders integrated header metadata and zeroed session metrics initially', async () => {
    const wrapper = mount(App)
    await vi.waitFor(() => expect(wrapper.text()).toContain('Model: test-model'))

    expect(fetchMock).toHaveBeenCalledTimes(2)
    expect(fetchMock).toHaveBeenCalledWith('/api/models-info')
    expect(wrapper.get('[aria-label="Chat metadata"]').text()).toContain('Model: test-model')
    expect(wrapper.text()).toContain('Context: 8192')
    expect(wrapper.text()).toContain('Input: 0')
    expect(wrapper.text()).toContain('Output: 0')
    expect(wrapper.text()).toContain('Cache read: 0')
    expect(wrapper.text()).toContain('Total: 0')
  })

  it('keeps delegated work in a responsive aside with an empty state', () => {
    const wrapper = mount(App)
    const layout = wrapper.get('[data-layout="chat-with-specialist-aside"]')

    expect(layout.classes()).toContain('lg:grid-cols-[minmax(0,1fr)_minmax(18rem,24rem)]')
    expect(
      layout
        .find('[data-layout-region="chat"]')
        .element.nextElementSibling?.getAttribute('data-layout-region'),
    ).toBe('specialist-aside')
    expect(wrapper.get('[data-layout-region="specialist-aside"] [data-empty-state]').text()).toBe(
      'No specialist work yet.',
    )
  })

  it('renders streamed delegated work outside the chat message flow', async () => {
    chatState.messages.value = [
      { id: 'u1', role: 'user', parts: [{ type: 'text', text: 'Research this' }] },
    ]
    const wrapper = mount(App)
    chatOptions.onData?.({
      type: 'data-delegated-specialist',
      data: {
        specialist: 'web_search',
        invocation_id: 'web-search-1',
        event: 'start',
        model: 'specialist-model',
        context_size: 16384,
      },
    })
    chatOptions.onData?.({
      type: 'data-delegated-specialist',
      data: {
        specialist: 'web_search',
        invocation_id: 'web-search-1',
        event: 'text',
        text: 'Live research',
      },
    })
    chatOptions.onData?.({
      type: 'data-delegated-specialist',
      data: {
        specialist: 'web_search',
        invocation_id: 'web-search-1',
        event: 'complete',
        input_tokens: 12,
        output_tokens: 8,
        cache_read_tokens: 4,
        total_tokens: 20,
      },
    })
    await nextTick()

    const aside = wrapper.get('[data-layout-region="specialist-aside"]')
    const specialist = aside.get('[data-specialist="web_search"]')
    expect(specialist.text()).toContain('Live research')
    expect(specialist.text()).toContain('Model: specialist-model')
    expect(specialist.text()).toContain('Context: 16384')
    expect(specialist.text()).toContain('Input: 12')
    expect(specialist.text()).toContain('Output: 8')
    expect(specialist.text()).toContain('Cache read: 4')
    expect(specialist.text()).toContain('Total: 20')
    expect(
      wrapper.get('[data-layout-region="chat"] [aria-label="Conversation"]').text(),
    ).not.toContain('Live research')
    expect(wrapper.text()).toContain('Research this')
  })

  it('keeps safe metadata values when model metadata fetch fails', async () => {
    fetchMock.mockRejectedValueOnce(new Error('offline'))
    const wrapper = mount(App)
    await nextTick()

    expect(wrapper.text()).toContain('Model: Unavailable')
    expect(wrapper.text()).toContain('Context: Unavailable')
    expect(wrapper.get('[aria-label="Send message"]')).toBeTruthy()
  })

  it('updates header metrics from the chat data stream', async () => {
    const wrapper = mount(App)
    await nextTick()
    chatOptions.onData?.({
      type: 'data-session-metrics',
      data: { input_tokens: 12, output_tokens: 8, cache_read_tokens: 4, total_tokens: 20 },
    })
    await nextTick()

    expect(wrapper.text()).toContain('Input: 12')
    expect(wrapper.text()).toContain('Output: 8')
    expect(wrapper.text()).toContain('Cache read: 4')
    expect(wrapper.text()).toContain('Total: 20')
  })

  it('resets cumulative header metrics when the active session changes', async () => {
    const store = useSessionStore()
    const first = store.createSession()
    const second = store.createSession()
    store.selectSession(first.id)
    const wrapper = mount(App)

    chatOptions.onData?.({
      type: 'data-session-metrics',
      data: { input_tokens: 12, output_tokens: 8, cache_read_tokens: 4, total_tokens: 20 },
    })
    await nextTick()
    expect(wrapper.text()).toContain('Input: 12')

    store.selectSession(second.id)
    await nextTick()

    expect(wrapper.text()).toContain('Input: 0')
    expect(wrapper.text()).toContain('Output: 0')
    expect(wrapper.text()).toContain('Cache read: 0')
    expect(wrapper.text()).toContain('Total: 0')
  })

  it('shows each session own model in the header badges', async () => {
    fetchMock.mockResolvedValue({
      ok: true,
      json: async () => ({
        models: [
          { id: 'alpha', context_size: 1234 },
          { id: 'beta', context_size: 5678 },
        ],
        active_model: 'alpha',
      }),
    })
    const store = useSessionStore()
    const defaultSession = store.createSession()
    const chosenSession = store.createSession()
    await store.updateSession({ ...chosenSession, model: 'beta' })

    const wrapper = mount(App)
    await vi.waitFor(() => expect(wrapper.text()).toContain('Context: 5678'))
    expect(wrapper.text()).toContain('Model: beta')

    store.selectSession(defaultSession.id)
    await vi.waitFor(() => expect(wrapper.text()).toContain('Context: 1234'))
    expect(wrapper.text()).toContain('Model: alpha')
  })

  it('renders dark extensible agent navigation with Signal active', () => {
    const wrapper = mount(App)
    expect(wrapper.get('[data-theme="dark"]')).toBeTruthy()
    expect(wrapper.get('[aria-label="Agent navigation"]')).toBeTruthy()
    expect(wrapper.text()).toContain('Agents')
    expect(wrapper.text()).toContain('Signal')
    expect(wrapper.get('[data-active="true"]')).toBeTruthy()
    expect(wrapper.get('[data-slot="sidebar-trigger"]')).toBeTruthy()
  })

  it('toggles sidebar without changing chat state or sending', async () => {
    const wrapper = mount(App)
    const trigger = wrapper.get('[data-slot="sidebar-trigger"]')
    const sidebar = wrapper.get('[data-slot="sidebar"]')
    expect(sidebar.attributes('data-state')).toBe('expanded')
    await trigger.trigger('click')
    expect(sidebar.attributes('data-state')).toBe('collapsed')
    await trigger.trigger('click')
    expect(sidebar.attributes('data-state')).toBe('expanded')
    expect(sendMessage).not.toHaveBeenCalled()
    expect(stop).not.toHaveBeenCalled()
    expect(clearError).not.toHaveBeenCalled()
    expect(chatState.messages.value).toEqual([])
  })

  it('keeps Signal discoverable when the sidebar collapses to icons', async () => {
    const wrapper = mount(App)
    const trigger = wrapper.get('[data-slot="sidebar-trigger"]')

    await trigger.trigger('click')

    expect(wrapper.get('[data-slot="sidebar"]').attributes('data-state')).toBe('collapsed')
    expect(wrapper.get('[data-sidebar="menu-button"][data-active="true"]')).toBeTruthy()
    expect(
      wrapper.get('[data-sidebar="menu-button"][data-active="true"]').attributes('aria-label'),
    ).toBe('Signal')
  })

  it('does not send whitespace-only input and sends a real message', async () => {
    const wrapper = mount(App)
    const input = wrapper.get('textarea')
    await input.setValue('   ')
    await wrapper.get('form').trigger('submit')
    expect(sendMessage).not.toHaveBeenCalled()
    await input.setValue('  Hello Signal  ')
    sendMessage.mockImplementationOnce(async ({ text }) => {
      chatState.messages.value = [
        { id: 'u1', role: 'user', parts: [{ type: 'text', text }] },
        { id: 'a1', role: 'assistant', parts: [{ type: 'text', text: 'Hello back' }] },
      ]
    })
    await wrapper.get('form').trigger('submit')
    expect(sendMessage).toHaveBeenCalledWith({ text: 'Hello Signal' })
    expect((input.element as HTMLTextAreaElement).value).toBe('')
    expect(wrapper.text()).toContain('Hello Signal')
    expect(wrapper.text()).toContain('Hello back')
  })

  it('populates the composer from prompt suggestions', async () => {
    const wrapper = mount(App)
    await wrapper.get('[aria-label="Example prompts"] button').trigger('click')
    expect((wrapper.get('textarea').element as HTMLTextAreaElement).value).toContain(
      'complex problem',
    )
  })

  it('uses same-origin chat when no API origin is configured', () => {
    mount(App)
    expect(transportOptions.api).toBe('/api/chat')
  })

  it('normalizes a configured API origin for the chat transport', () => {
    vi.stubEnv('VITE_API_URL', ' https://api.example/// ')
    mount(App)
    expect(transportOptions.api).toBe('https://api.example/api/chat')
  })

  it('uses the history-cleaning service for outgoing transport messages', () => {
    mount(App)
    const result = transportOptions.prepareSendMessagesRequest?.({
      id: 'chat-1',
      trigger: 'submit-message',
      messageId: 'u2',
      messages: [
        {
          id: 'a1',
          role: 'assistant',
          parts: [
            {
              type: 'reasoning',
              text: 'think',
              id: 'reasoning-1',
              providerMetadata: { openai: {} },
              state: 'done',
            },
            { type: 'tool-hello_world', state: 'output-available', toolName: 'hello_world' },
          ],
        },
      ],
    })

    expect(result).toEqual({
      body: {
        id: 'chat-1',
        trigger: 'submit-message',
        messageId: 'u2',
        messages: [
          {
            id: 'a1',
            role: 'assistant',
            parts: [
              { type: 'reasoning', text: 'think' },
              { type: 'tool-hello_world', state: 'output-available', toolName: 'hello_world' },
            ],
          },
        ],
      },
    })
  })

  it('renders user and assistant text while ignoring unsupported parts', () => {
    chatState.messages.value = [
      { id: 'u1', role: 'user', parts: [{ type: 'text', text: 'Hello' }] },
      {
        id: 'a1',
        role: 'assistant',
        parts: [
          { type: 'reasoning', text: 'hidden' },
          { type: 'text', text: 'Hi there' },
        ],
      },
    ]
    const wrapper = mount(App)
    expect(wrapper.text()).toContain('Hello')
    expect(wrapper.text()).toContain('Hi there')
    expect(wrapper.text()).not.toContain('hidden')
  })

  it('renders tool-call progress, results, and failures without hiding conversation text', () => {
    chatState.messages.value = [
      { id: 'u1', role: 'user', parts: [{ type: 'text', text: 'Find greeting' }] },
      {
        id: 'a1',
        role: 'assistant',
        parts: [
          { type: 'tool-hello_world', state: 'input-streaming', toolName: 'hello_world' },
          { type: 'tool-hello_world', state: 'output-available', toolName: 'hello_world' },
          {
            type: 'tool-web_fetch',
            state: 'output-error',
            toolName: 'web_fetch',
            errorText: 'Unavailable',
          },
          { type: 'text', text: 'Here is the result.' },
        ],
      },
    ]
    const wrapper = mount(App)
    expect(wrapper.text()).toContain('hello_world: receiving input')
    expect(wrapper.text()).toContain('hello_world: result available')
    expect(wrapper.text()).toContain('web_fetch: failed — Unavailable')
    expect(wrapper.text()).toContain('Here is the result.')
    expect(wrapper.get('[aria-label="Send message"]')).toBeTruthy()
  })

  it('uses a safe generic label for incomplete or unknown tool states', () => {
    chatState.messages.value = [
      {
        id: 'a1',
        role: 'assistant',
        parts: [{ type: 'tool-unknown', toolName: 'unknown_tool', state: 'future-state' }],
      },
    ]
    const wrapper = mount(App)
    expect(wrapper.text()).toContain('unknown_tool: tool activity')
  })

  it('shows stop and loading state while streaming', async () => {
    chatState.messages.value = [
      { id: 'u1', role: 'user', parts: [{ type: 'text', text: 'Hello' }] },
    ]
    chatState.status.value = 'streaming'
    const wrapper = mount(App)
    expect(wrapper.get('[aria-label="Stop generating"]')).toBeTruthy()
    expect(wrapper.get('[role="status"]').text()).toContain('Signal is thinking')
    expect(wrapper.get('textarea').attributes('disabled')).toBeDefined()
    await wrapper.get('[aria-label="Stop generating"]').trigger('click')
    expect(stop).toHaveBeenCalled()
  })

  it('blocks new chat while the conversation is busy', async () => {
    const store = useSessionStore()
    store.createSession()
    chatState.status.value = 'submitted'
    const wrapper = mount(App)

    await wrapper.get('[aria-label="Start a new chat"]').trigger('click')

    expect(store.sessions).toHaveLength(1)
    expect(stop).not.toHaveBeenCalled()
    expect(clearError).not.toHaveBeenCalled()
  })

  it('deletes a session immediately without selecting its row', async () => {
    const store = useSessionStore()
    const first = store.createSession()
    const second = store.createSession()
    first.title = 'First chat'
    second.title = 'Second chat'
    const deleteSession = vi.spyOn(store, 'deleteSession')
    const selectSession = vi.spyOn(store, 'selectSession')
    const wrapper = mount(App)

    await wrapper.get(`[aria-label="Delete ${first.title}"]`).trigger('click')

    expect(deleteSession).toHaveBeenCalledWith(first.id)
    expect(selectSession).not.toHaveBeenCalled()
    expect(store.sessions.map(({ id }) => id)).toEqual([second.id])
    expect(wrapper.text()).not.toContain(first.title)
    expect(wrapper.text()).toContain(second.title)
  })

  it.each(['submitted', 'streaming'] as const)(
    'disables session deletion while %s',
    async (status) => {
      const store = useSessionStore()
      const first = store.createSession()
      store.createSession()
      const deleteSession = vi.spyOn(store, 'deleteSession')
      const selectSession = vi.spyOn(store, 'selectSession')
      const createSession = vi.spyOn(store, 'createSession')
      chatState.status.value = status
      const wrapper = mount(App)
      await nextTick()

      const deleteControls = wrapper.findAll('[aria-label^="Delete "]')
      expect(deleteControls).toHaveLength(2)
      expect(deleteControls.every((control) => control.attributes('disabled') !== undefined)).toBe(
        true,
      )

      for (const control of deleteControls) await control.trigger('click')

      expect(deleteSession).not.toHaveBeenCalled()
      expect(selectSession).not.toHaveBeenCalled()
      expect(createSession).not.toHaveBeenCalled()
      expect(store.sessions.map(({ id }) => id)).toContain(first.id)
    },
  )

  it('deletes the active session using the store fallback without confirmation', async () => {
    const store = useSessionStore()
    const first = store.createSession()
    const second = store.createSession()
    first.title = 'First chat'
    second.title = 'Second chat'
    store.selectSession(first.id)
    const confirm = vi.spyOn(window, 'confirm')
    const wrapper = mount(App)

    await wrapper.get(`[aria-label="Delete ${first.title}"]`).trigger('click')
    await nextTick()

    expect(store.activeSessionId).toBe(second.id)
    expect(store.sessions.map(({ id }) => id)).toEqual([second.id])
    expect(confirm).not.toHaveBeenCalled()
  })

  it('shows retry on error and clears the conversation for new chat', async () => {
    chatState.messages.value = [
      { id: 'u1', role: 'user', parts: [{ type: 'text', text: 'Hello' }] },
    ]
    chatState.error.value = new Error('Backend unavailable')
    const wrapper = mount(App)
    expect(wrapper.get('[role="alert"]').text()).toContain('Backend unavailable')
    await wrapper.get('[role="alert"] button').trigger('click')
    expect(clearError).toHaveBeenCalled()
    expect(regenerate).toHaveBeenCalled()
    await wrapper.get('[aria-label="Start a new chat"]').trigger('click')
    expect(stop).toHaveBeenCalled()
    expect(chatState.messages.value).toEqual([])
    expect(clearError).toHaveBeenCalledTimes(2)
  })

  it.each(['submitted', 'streaming'] as const)('disables duplicate actions while %s', (status) => {
    chatState.status.value = status
    const wrapper = mount(App)
    expect(wrapper.get('textarea').attributes('disabled')).toBeDefined()
    expect(wrapper.get('[aria-label="Stop generating"]')).toBeTruthy()
  })

  it.each(['submitted', 'streaming'] as const)(
    'locks all session navigation while %s',
    async (status) => {
      const store = useSessionStore()
      store.createSession()
      store.createSession()
      const createSession = vi.spyOn(store, 'createSession')
      const selectSession = vi.spyOn(store, 'selectSession')
      chatState.status.value = status

      const wrapper = mount(App)
      await nextTick()
      const controls = wrapper.findAll('[aria-label="Start a new chat"], [aria-label^="Select "]')

      expect(controls).toHaveLength(4)
      expect(controls.every((control) => control.attributes('disabled') !== undefined)).toBe(true)
      expect(wrapper.get('[aria-label="Stop generating"]')).toBeTruthy()

      for (const control of controls) await control.trigger('click')
      expect(createSession).not.toHaveBeenCalled()
      expect(selectSession).not.toHaveBeenCalled()
    },
  )

  it.each(['submitted', 'streaming'] as const)(
    'unlocks session navigation immediately when stopping %s generation',
    async (status) => {
      const store = useSessionStore()
      store.createSession()
      store.createSession()
      chatState.status.value = status
      const wrapper = mount(App)
      await nextTick()

      await wrapper.get('[aria-label="Stop generating"]').trigger('click')

      const controls = wrapper.findAll('[aria-label="Start a new chat"], [aria-label^="Select "]')
      expect(stop).toHaveBeenCalled()
      expect(controls.every((control) => control.attributes('disabled') === undefined)).toBe(true)
    },
  )

  it('unlocks session navigation after completion', async () => {
    const store = useSessionStore()
    store.createSession()
    store.createSession()
    chatState.status.value = 'submitted'
    const wrapper = mount(App)
    const createSession = vi.spyOn(store, 'createSession')

    chatState.status.value = 'ready'
    await nextTick()

    const controls = wrapper.findAll('[aria-label="Start a new chat"], [aria-label^="Select "]')
    expect(controls.every((control) => control.attributes('disabled') === undefined)).toBe(true)
    await controls[0]?.trigger('click')
    expect(createSession).toHaveBeenCalledTimes(1)
  })

  it.each(['ready', 'error'] as const)(
    'keeps session navigation enabled when %s',
    async (status) => {
      const store = useSessionStore()
      store.createSession()
      chatState.status.value = status
      const wrapper = mount(App)
      await nextTick()

      const controls = wrapper.findAll('[aria-label="Start a new chat"], [aria-label^="Select "]')
      expect(controls.every((control) => control.attributes('disabled') === undefined)).toBe(true)
      expect(wrapper.get('[aria-label="Send message"]')).toBeTruthy()
    },
  )

  it.each(['ready', 'error'] as const)('restores composer actions when %s', (status) => {
    chatState.status.value = status
    const wrapper = mount(App)
    wrapper.get('textarea').setValue('ready to send')
    expect(wrapper.get('textarea').attributes('disabled')).toBeUndefined()
    expect(wrapper.get('[aria-label="Send message"]')).toBeTruthy()
  })
})
