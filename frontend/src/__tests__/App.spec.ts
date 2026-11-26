import { afterEach, describe, it, expect, vi, beforeEach } from 'vitest'
import { enableAutoUnmount, flushPromises, mount } from '@vue/test-utils'
import { nextTick, ref } from 'vue'
import { createPinia, setActivePinia } from 'pinia'
import App from '../App.vue'
import { useSessionStore } from '../stores/session/session'

const toast = vi.hoisted(() => ({
  success: vi.fn<(message: string, options?: unknown) => void>(),
  error: vi.fn<(message: string) => void>(),
}))
vi.mock('vue-sonner', async () => {
  const { defineComponent } = await import('vue')
  return { toast, Toaster: defineComponent({ render: () => null }) }
})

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
const fetchMock = vi.fn<(url: string) => Promise<ModelInfoResponse>>()

function modelInfoResponse() {
  return {
    ok: true,
    json: async () => ({
      models: [{ id: 'test-model', context_size: 8192 }],
      active_model: 'test-model',
    }),
  }
}

function agentsResponse(agents: unknown[] = []) {
  return { ok: true, json: async () => ({ agents }) }
}

function routeFetch(
  agents: unknown[] = [],
): (url: string) => Promise<{ ok: boolean; json: () => Promise<unknown> }> {
  return async (url: string) =>
    url.endsWith('/api/agents') ? agentsResponse(agents) : modelInfoResponse()
}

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
    fetchMock.mockImplementation(routeFetch())
    vi.stubGlobal('fetch', fetchMock)
  })

  it('renders the responsive console instead of the starter screen', () => {
    const wrapper = mount(App)
    expect(wrapper.get('[aria-label="AI chat console"]')).toBeTruthy()
    expect(wrapper.get('[data-slot="card-title"]').text()).toContain('Signal')
    expect(wrapper.get('textarea').attributes('placeholder')).toBe('Message Signal...')
    expect(wrapper.text()).not.toContain('You did it!')
  })

  it('renders zeroed context usage in the composer initially', async () => {
    const wrapper = mount(App)
    await vi.waitFor(() => expect(wrapper.text()).toContain('0 / 8192'))

    expect(fetchMock).toHaveBeenCalledTimes(2)
    expect(fetchMock).toHaveBeenCalledWith('/api/models-info')
    expect(fetchMock).toHaveBeenCalledWith('/api/agents')
    expect(wrapper.get('[data-slot="card-title"]').text()).toContain('Signal console')
    const details = wrapper.get('[aria-label="Chat metadata"]')
    expect(details.text()).toContain('Context usage0%')
    expect(details.text()).toContain('Prompt tokens0')
    expect(details.text()).toContain('Completion0')
    expect(details.text()).toContain('Cache read0')
    expect(details.text()).toContain('0 / 8192')
  })

  it('renders no delegated work and no specialist region before any run', () => {
    const wrapper = mount(App)

    expect(wrapper.get('[aria-label="AI chat console"]')).toBeTruthy()
    expect(wrapper.find('[data-layout-region="specialist-aside"]').exists()).toBe(false)
    expect(wrapper.find('[data-specialist]').exists()).toBe(false)
  })

  it('renders streamed delegated work inline in the assistant reply, collapsible', async () => {
    chatState.messages.value = [
      { id: 'u1', role: 'user', parts: [{ type: 'text', text: 'Research this' }] },
      { id: 'a1', role: 'assistant', parts: [{ type: 'text', text: 'Working on it' }] },
    ]
    const wrapper = mount(App)
    chatOptions.onData?.({
      type: 'data-delegated-specialist',
      data: {
        specialist: 'web_research',
        invocation_id: 'web-search-1',
        event: 'start',
        model: 'specialist-model',
        context_size: 16384,
      },
    })
    chatOptions.onData?.({
      type: 'data-delegated-specialist',
      data: {
        specialist: 'web_research',
        invocation_id: 'web-search-1',
        event: 'text',
        text: 'Live research',
      },
    })
    chatOptions.onData?.({
      type: 'data-delegated-specialist',
      data: {
        specialist: 'web_research',
        invocation_id: 'web-search-1',
        event: 'complete',
        input_tokens: 12,
        output_tokens: 8,
        cache_read_tokens: 4,
        total_tokens: 20,
      },
    })
    await nextTick()

    // 009: the run belongs to the assistant reply, not a separate region beside the thread
    const chat = wrapper.get('[data-layout-region="chat"]')
    expect(wrapper.find('[data-layout-region="specialist-aside"]').exists()).toBe(false)
    expect(wrapper.find('aside').exists()).toBe(false)
    const assistantReply = chat.get('[data-role="assistant"]')
    const panel = assistantReply.get('[data-specialist="web_research"]')
    expect(panel.text()).toContain('Web research')
    expect(panel.text()).toContain('Live research')
    expect(panel.text()).toContain('Input: 12')
    expect(panel.text()).toContain('Output: 8')
    expect(panel.text()).toContain('Cache read: 4')
    expect(panel.text()).not.toContain('Model:')
    expect(panel.text()).not.toContain('Context:')
    expect(chat.get('[aria-label="Conversation"]').text()).toContain('Live research')
    expect(wrapper.text()).toContain('Research this')
    expect(panel.element.previousElementSibling).toBeNull() // rows lead the reply content

    const collapsible = panel.get('[data-slot="trace-collapsible"]')
    expect(collapsible.attributes('data-state')).toBe('closed') // auto-collapsed on completion
    await panel.get('[data-slot="trace-collapsible-trigger"]').trigger('click')
    expect(collapsible.attributes('data-state')).toBe('open')
  })

  it('keeps safe metadata values when model metadata fetch fails', async () => {
    fetchMock.mockImplementation(async (url: string) => {
      if (url.endsWith('/api/models-info')) throw new Error('offline')
      return agentsResponse()
    })
    const wrapper = mount(App)
    await nextTick()

    const details = wrapper.get('[aria-label="Chat metadata"]')
    expect(details.text()).toContain('Context usageUnavailable')
    expect(details.text()).toContain('/ Unavailable')
    expect(wrapper.get('[aria-label="Send message"]')).toBeTruthy()
  })

  it('updates composer context usage from the chat data stream', async () => {
    const wrapper = mount(App)
    await vi.waitFor(() => expect(wrapper.text()).toContain('0 / 8192'))
    chatOptions.onData?.({
      type: 'data-session-metrics',
      data: { input_tokens: 12, output_tokens: 8, cache_read_tokens: 4, total_tokens: 20 },
    })
    await nextTick()

    const details = wrapper.get('[aria-label="Chat metadata"]')
    expect(details.text()).toContain('Prompt tokens12')
    expect(details.text()).toContain('Completion8')
    expect(details.text()).toContain('Cache read4')
    expect(details.text()).toContain('20 / 8192')
  })

  it('resets cumulative context usage when the active session changes', async () => {
    const store = useSessionStore()
    const first = store.createSession()
    const second = store.createSession()
    store.selectSession(first.id)
    const wrapper = mount(App)
    await vi.waitFor(() => expect(wrapper.text()).toContain('Prompt tokens0'))

    chatOptions.onData?.({
      type: 'data-session-metrics',
      data: { input_tokens: 12, output_tokens: 8, cache_read_tokens: 4, total_tokens: 20 },
    })
    await nextTick()
    expect(wrapper.text()).toContain('Prompt tokens12')

    store.selectSession(second.id)
    await nextTick()

    const details = wrapper.get('[aria-label="Chat metadata"]')
    expect(details.text()).toContain('Prompt tokens0')
    expect(details.text()).toContain('Completion0')
    expect(details.text()).toContain('Cache read0')
    expect(details.text()).toContain('0 / 8192')
  })

  it('re-anchors the keyed MessageScroller thread when switching sessions', async () => {
    const store = useSessionStore()
    const first = store.createSession()
    const second = store.createSession()
    await store.updateSession({
      ...second,
      messages: [{ id: 'u2', role: 'user', parts: [{ type: 'text', text: 'second' }] }] as never,
    })
    store.selectSession(first.id)
    chatState.messages.value = [
      { id: 'u1', role: 'user', parts: [{ type: 'text', text: 'first' }] },
    ]

    const wrapper = mount(App)
    await nextTick()
    const messageIds = () =>
      wrapper.findAll('[data-message-id]').map((item) => item.attributes('data-message-id'))
    expect(messageIds()).toEqual(['u1'])

    store.selectSession(second.id)
    await nextTick()
    expect(messageIds()).toEqual(['u2'])
  })

  it('reflects each session own model in the composer model selector', async () => {
    fetchMock.mockImplementation(async (url: string) =>
      url.endsWith('/api/agents')
        ? agentsResponse()
        : {
            ok: true,
            json: async () => ({
              models: [
                { id: 'alpha', context_size: 1234 },
                { id: 'beta', context_size: 5678 },
              ],
              active_model: 'alpha',
            }),
          },
    )
    const store = useSessionStore()
    const defaultSession = store.createSession()
    const chosenSession = store.createSession()
    await store.updateSession({ ...chosenSession, model: 'beta' })

    const wrapper = mount(App)
    const triggerLabel = () => wrapper.get('#chat-model').attributes('aria-label')
    await vi.waitFor(() => expect(triggerLabel()).toBe('Model: beta'))

    store.selectSession(defaultSession.id)
    await vi.waitFor(() => expect(triggerLabel()).toBe('Model: Server default'))
  })

  it('renders dark extensible agent navigation without an agent list', async () => {
    const wrapper = mount(App)
    expect(wrapper.get('[data-theme="dark"]')).toBeTruthy()
    expect(wrapper.get('[aria-label="Agent navigation"]')).toBeTruthy()
    expect(wrapper.text()).toContain('Signal')
    expect(wrapper.text()).not.toContain('Agents')
    await vi.waitFor(() => expect(wrapper.get('[data-active="true"]')).toBeTruthy())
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

  it('keeps the active session discoverable when the sidebar collapses to icons', async () => {
    const wrapper = mount(App)
    await vi.waitFor(() =>
      expect(wrapper.get('[data-sidebar="menu-button"][data-active="true"]')).toBeTruthy(),
    )
    const trigger = wrapper.get('[data-slot="sidebar-trigger"]')

    await trigger.trigger('click')

    expect(wrapper.get('[data-slot="sidebar"]').attributes('data-state')).toBe('collapsed')
    expect(wrapper.get('[data-sidebar="menu-button"][data-active="true"]')).toBeTruthy()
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

  it('lists sidebar sessions most recent first', async () => {
    const store = useSessionStore()
    store.createSession()
    const third = store.createSession()
    third.title = 'Third chat'
    await nextTick()

    const wrapper = mount(App)
    await vi.waitFor(() => expect(wrapper.findAll('[aria-label^="Select "]')).toHaveLength(2))

    const titles = wrapper.findAll('[aria-label^="Select "]').map((c) => c.attributes('aria-label'))
    expect(titles).toEqual(['Select Third chat', 'Select New chat'])
  })

  it('tags the chat panel header with the session currently open', async () => {
    const store = useSessionStore()
    store.createSession()
    const older = store.createSession()
    older.title = 'Older chat'
    store.selectSession(older.id)
    await nextTick()

    const wrapper = mount(App)
    await vi.waitFor(() =>
      expect(wrapper.get('[aria-label="Current session"]').text()).toContain('Older chat'),
    )

    store.createSession()
    await vi.waitFor(() =>
      expect(wrapper.get('[aria-label="Current session"]').text()).toContain('New chat'),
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

  it('switches to the agent administration view and back without leaving the app', async () => {
    fetchMock.mockImplementation(
      routeFetch([
        {
          name: 'orchestrator',
          provider: 'https://api.example/v1',
          default_model: 'test-model',
          models: [{ id: 'test-model', context_size: 8192 }],
        },
      ]),
    )
    const wrapper = mount(App)

    await wrapper.get('[aria-label="Open agent administration"]').trigger('click')
    await vi.waitFor(() => expect(wrapper.find('[data-agent="orchestrator"]').exists()).toBe(true))

    expect(wrapper.text()).toContain('Agent administration')
    expect(wrapper.get('[aria-label="AI chat console"]').attributes('style')).toContain(
      'display: none',
    )
    expect(wrapper.get('#admin-model-orchestrator').findAll('option')).toHaveLength(2)

    await wrapper.get('[aria-label="Open chat view"]').trigger('click')
    expect(wrapper.get('[aria-label="AI chat console"]').attributes('style') ?? '').not.toContain(
      'display: none',
    )
    expect(wrapper.find('[data-agent="orchestrator"]').exists()).toBe(false)
  })

  it('keeps the chat mounted while the logs are shown, so a running answer survives', async () => {
    const wrapper = mount(App)

    await wrapper.get('[aria-label="Open backend logs"]').trigger('click')

    expect(wrapper.text()).toContain('Backend logs')
    expect(wrapper.get('[aria-label="AI chat console"]').attributes('style')).toContain(
      'display: none',
    )
    await wrapper.get('[aria-label="Open chat view"]').trigger('click')
    expect(wrapper.get('[aria-label="AI chat console"]').attributes('style') ?? '').not.toContain(
      'display: none',
    )
    expect(wrapper.find('[aria-label="Backend logs"]').exists()).toBe(false)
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
    expect(wrapper.text()).toContain('Running hello_world')
    expect(wrapper.text()).toContain('Ran hello_world')
    expect(wrapper.text()).toContain('Failed to run web_fetch')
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
    expect(wrapper.text()).toContain('Tool activity unknown_tool')
  })

  it('shows stop and loading state while streaming', async () => {
    chatState.messages.value = [
      { id: 'u1', role: 'user', parts: [{ type: 'text', text: 'Hello' }] },
    ]
    chatState.status.value = 'streaming'
    const wrapper = mount(App)
    expect(wrapper.get('[aria-label="Stop generating"]')).toBeTruthy()
    expect(wrapper.get('[role="status"]').text()).toContain('Signal is thinking')
    expect(wrapper.get('textarea').attributes('disabled')).toBeUndefined()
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

  function confirmationDialog(): HTMLElement | null {
    return document.body.querySelector<HTMLElement>('[role="alertdialog"]')
  }
  function dialogButton(label: string): HTMLButtonElement {
    const button = [...(confirmationDialog()?.querySelectorAll('button') ?? [])].find(
      (candidate) => candidate.textContent?.trim() === label,
    )
    if (!button) throw new Error(`No "${label}" button in the dialog`)
    return button
  }

  it('asks for confirmation before deleting a session, then announces it', async () => {
    const store = useSessionStore()
    const first = store.createSession()
    const second = store.createSession()
    first.title = 'First chat'
    second.title = 'Second chat'
    // IndexedDB is not available here: the store's own persistence is covered by its spec.
    const remove = store.deleteSession
    const deleteSession = vi.spyOn(store, 'deleteSession').mockImplementation(async (id) => {
      await remove(id)
      return true
    })
    const selectSession = vi.spyOn(store, 'selectSession')
    const wrapper = mount(App, { attachTo: document.body })

    await wrapper.get(`[aria-label="Delete ${first.title}"]`).trigger('click')
    await flushPromises()

    expect(confirmationDialog()?.textContent).toContain('First chat')
    expect(deleteSession).not.toHaveBeenCalled()
    expect(store.sessions).toHaveLength(2)

    dialogButton('Delete').click()
    await flushPromises()

    expect(deleteSession).toHaveBeenCalledWith(first.id)
    expect(selectSession).not.toHaveBeenCalled()
    expect(store.sessions.map(({ id }) => id)).toEqual([second.id])
    expect(toast.success).toHaveBeenCalledWith('Session deleted', expect.anything())
    expect(wrapper.text()).not.toContain(first.title)
  })

  it('keeps the session and stays silent when the deletion is cancelled', async () => {
    const store = useSessionStore()
    const first = store.createSession()
    first.title = 'First chat'
    const deleteSession = vi.spyOn(store, 'deleteSession')
    const wrapper = mount(App, { attachTo: document.body })

    await wrapper.get(`[aria-label="Delete ${first.title}"]`).trigger('click')
    await flushPromises()
    dialogButton('Cancel').click()
    await flushPromises()

    expect(deleteSession).not.toHaveBeenCalled()
    expect(store.sessions.map(({ id }) => id)).toEqual([first.id])
    expect(toast.success).not.toHaveBeenCalled()
  })

  it('reports an error instead of a success when the session could not be removed', async () => {
    const store = useSessionStore()
    const first = store.createSession()
    first.title = 'First chat'
    vi.spyOn(store, 'deleteSession').mockResolvedValue(false)
    const wrapper = mount(App, { attachTo: document.body })

    await wrapper.get(`[aria-label="Delete ${first.title}"]`).trigger('click')
    await flushPromises()
    dialogButton('Delete').click()
    await flushPromises()

    expect(toast.success).not.toHaveBeenCalled()
    expect(toast.error).toHaveBeenCalled()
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

  it('deletes the active session using the store fallback once confirmed', async () => {
    const store = useSessionStore()
    const first = store.createSession()
    const second = store.createSession()
    first.title = 'First chat'
    second.title = 'Second chat'
    store.selectSession(first.id)
    const wrapper = mount(App, { attachTo: document.body })

    await wrapper.get(`[aria-label="Delete ${first.title}"]`).trigger('click')
    await flushPromises()
    dialogButton('Delete').click()
    await flushPromises()

    expect(store.activeSessionId).toBe(second.id)
    expect(store.sessions.map(({ id }) => id)).toEqual([second.id])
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

  it.each(['submitted', 'streaming'] as const)('keeps the composer live while %s', (status) => {
    chatState.status.value = status
    const wrapper = mount(App)
    expect(wrapper.get('textarea').attributes('disabled')).toBeUndefined()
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

      expect(controls).toHaveLength(3)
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
    await wrapper.get('[aria-label="Start a new chat"]').trigger('click')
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
