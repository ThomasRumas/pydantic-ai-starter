import 'fake-indexeddb/auto'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { enableAutoUnmount, mount } from '@vue/test-utils'
import { createPinia, setActivePinia } from 'pinia'
import { nextTick, ref } from 'vue'
import type { UIMessage } from 'ai'
import ChatPanel from './ChatPanel.vue'
import { useAgentPreferencesStore } from '../../stores/agent-preferences/agent-preferences'
import { useSessionStore } from '../../stores/session/session.ts'
import { SessionDatabase } from '../../services/session/session.database'

const messages = vi.hoisted(() => ({ value: [] as unknown[] }))
const status = ref('ready')
const error = ref<Error | undefined>()
const fetchMock = vi.fn<(url: string) => Promise<{ ok: boolean; json: () => Promise<unknown> }>>()
const sendMessage = vi
  .fn<({ text }: { text: string }) => Promise<void>>()
  .mockResolvedValue(undefined)
const stop = vi.fn<() => void>()
const clearError = vi.fn<() => void>()
const regenerate = vi.fn<() => Promise<void>>().mockResolvedValue(undefined)
let transportOptions: {
  prepareSendMessagesRequest?: (request: {
    id: string
    messages: unknown[]
    trigger: string
    messageId: string
  }) => { headers?: Record<string, string>; body: unknown }
} = {}
let chatOptions: { onData?: (data: { type: string; data?: unknown }) => void } = {}
vi.mock('ai', () => ({
  DefaultChatTransport: class {
    constructor(options: unknown) {
      transportOptions = options as typeof transportOptions
      Object.assign(this, options)
    }
  },
}))
vi.mock('@ai-sdk/vue', () => ({
  Chat: class {
    get messages() {
      return messages.value
    }
    set messages(value: unknown[]) {
      messages.value = value
    }
    get status() {
      return status.value
    }
    get error() {
      return error.value
    }
    sendMessage = sendMessage
    stop = stop
    clearError = clearError
    regenerate = regenerate
    constructor(options: unknown) {
      chatOptions = options as typeof chatOptions
    }
  },
}))

describe('ChatPanel', () => {
  enableAutoUnmount(afterEach)
  beforeEach(async () => {
    setActivePinia(createPinia())
    messages.value = []
    status.value = 'ready'
    error.value = undefined
    vi.clearAllMocks()
    chatOptions = {}
    transportOptions = {}
    vi.stubGlobal('fetch', fetchMock)
    fetchMock.mockResolvedValue({
      ok: true,
      json: async () => ({ models: [{ id: 'model-a', context_size: 8192 }, { id: 'model-b' }] }),
    })
    await new SessionDatabase().clear()
  })

  const menuRadioItems = () =>
    Array.from(document.body.querySelectorAll<HTMLElement>('[data-slot="dropdown-menu-radio-item"]'))

  async function openModelMenu(wrapper: ReturnType<typeof mount>) {
    // idempotent: re-clicking an open trigger would toggle the menu closed
    if (wrapper.get('#chat-model').attributes('aria-expanded') !== 'true') {
      await wrapper.get('#chat-model').trigger('click')
    }
    await vi.waitFor(() => expect(menuRadioItems().length).toBeGreaterThan(0))
  }

  async function pickModel(wrapper: ReturnType<typeof mount>, label: string) {
    await openModelMenu(wrapper)
    const item = menuRadioItems().find((el) => el.textContent?.trim() === label)
    if (!item) throw new Error(`Model menu is missing "${label}"`)
    item.click()
    await vi.waitFor(() =>
      expect(wrapper.get('#chat-model').attributes('aria-label')).toBe(`Model: ${label}`),
    )
  }

  it('sends active session id in chat transport headers', async () => {
    const store = useSessionStore()
    store.createSession()
    mount(ChatPanel)

    const request = transportOptions.prepareSendMessagesRequest?.({
      id: 'chat',
      messages: [],
      trigger: 'submit-message',
      messageId: 'message',
    })

    expect(request?.headers).toEqual({ 'x-session-id': store.activeSessionId })
  })

  it('carries the selected model in the chat transport body and the session store', async () => {
    const store = useSessionStore()
    store.createSession()
    const wrapper = mount(ChatPanel)
    await vi.waitFor(() =>
      expect(wrapper.get('#chat-model').attributes('aria-label')).toBe('Model: Server default'),
    )

    await pickModel(wrapper, 'model-b')

    expect(store.activeSession?.model).toBe('model-b')
    const request = transportOptions.prepareSendMessagesRequest?.({
      id: 'chat',
      messages: [],
      trigger: 'submit-message',
      messageId: 'message',
    })
    expect(request?.body).toEqual(
      expect.objectContaining({
        id: 'chat',
        trigger: 'submit-message',
        messageId: 'message',
        model: 'model-b',
      }),
    )
  })

  it('carries saved agent model preferences in the chat transport body', async () => {
    const store = useSessionStore()
    store.createSession()
    fetchMock.mockImplementation(async (url: string) =>
      url.endsWith('/api/agents')
        ? {
            ok: true,
            json: async () => ({
              agents: [
                {
                  name: 'web_research',
                  provider: 'https://api.example/v1',
                  default_model: 'model-a',
                  models: [{ id: 'model-a' }, { id: 'model-b' }],
                },
              ],
            }),
          }
        : {
            ok: true,
            json: async () => ({ models: [{ id: 'model-a' }, { id: 'model-b' }] }),
          },
    )
    const preferences = useAgentPreferencesStore()
    await preferences.load()
    preferences.setModel('web_research', 'model-b')
    mount(ChatPanel)

    const request = transportOptions.prepareSendMessagesRequest?.({
      id: 'chat',
      messages: [],
      trigger: 'submit-message',
      messageId: 'message',
    })

    expect(request?.body).toEqual(
      expect.objectContaining({ agent_models: { web_research: 'model-b' } }),
    )
  })

  it('omits the model from the chat transport body when the server default is selected', async () => {
    const store = useSessionStore()
    store.createSession()
    const wrapper = mount(ChatPanel)
    await vi.waitFor(() =>
      expect(wrapper.get('#chat-model').attributes('aria-label')).toBe('Model: Server default'),
    )
    await pickModel(wrapper, 'model-a')
    await pickModel(wrapper, 'Server default')

    expect(store.activeSession?.model).toBeUndefined()
    const request = transportOptions.prepareSendMessagesRequest?.({
      id: 'chat',
      messages: [],
      trigger: 'submit-message',
      messageId: 'message',
    })
    expect(request?.body).toEqual(expect.objectContaining({ id: 'chat' }))
    const body: { model?: unknown } | undefined = request?.body as { model?: unknown } | undefined
    expect(body?.model).toBeUndefined()
  })

  it('lists catalog ids after the server default and restores each session selection when switching', async () => {
    const store = useSessionStore()
    const first = store.createSession()
    const wrapper = mount(ChatPanel)
    await openModelMenu(wrapper)
    expect(menuRadioItems().map((item) => item.textContent?.trim())).toEqual([
      'Server default',
      'model-a',
      'model-b',
    ])
    expect(
      document.body.querySelector('[data-slot="dropdown-menu-radio-item"][data-state="checked"]')
        ?.textContent,
    ).toContain('Server default')

    await pickModel(wrapper, 'model-a')
    const second = store.createSession()
    store.selectSession(first.id)
    await nextTick()
    expect(wrapper.get('#chat-model').attributes('aria-label')).toBe('Model: model-a')
    await openModelMenu(wrapper)
    expect(
      document.body.querySelector('[data-slot="dropdown-menu-radio-item"][data-state="checked"]')
        ?.textContent,
    ).toContain('model-a')

    store.selectSession(second.id)
    await nextTick()
    expect(wrapper.get('#chat-model').attributes('aria-label')).toBe('Model: Server default')
  })

  it('offers only the server default after the catalog fetch fails', async () => {
    fetchMock.mockRejectedValueOnce(new Error('offline'))
    const store = useSessionStore()
    store.createSession()
    const wrapper = mount(ChatPanel)

    await vi.waitFor(() => expect(fetchMock).toHaveBeenCalled())
    await nextTick()
    await openModelMenu(wrapper)
    expect(menuRadioItems().map((item) => item.textContent?.trim())).toEqual(['Server default'])
    expect(uploadInput(wrapper).disabled).toBe(true)
  })

  it('keeps the full long model id in the aria-label while the truncated button clips it', async () => {
    const longId = 'meta-llama-4-complex-scientific-reasoning-405b-instruct-preview-v3'
    mediaCatalog([{ id: longId }])
    const store = useSessionStore()
    store.createSession()
    const wrapper = mount(ChatPanel)
    await vi.waitFor(() =>
      expect(wrapper.get('#chat-model').attributes('aria-label')).toBe('Model: Server default'),
    )

    await pickModel(wrapper, longId)

    const trigger = wrapper.get('#chat-model')
    expect(trigger.attributes('aria-label')).toBe(`Model: ${longId}`)
    expect(trigger.classes()).toContain('max-w-36')
    expect(store.activeSession?.model).toBe(longId)
  })

  it('disables the model trigger and blocks the menu while the chat is busy', async () => {
    const store = useSessionStore()
    store.createSession()
    const wrapper = mount(ChatPanel)
    await vi.waitFor(() =>
      expect(wrapper.get('#chat-model').attributes('aria-label')).toBe('Model: Server default'),
    )
    // same reason as the attach button: the trigger must not submit the composer form
    expect(wrapper.get('#chat-model').attributes('type')).toBe('button')

    status.value = 'streaming'
    await nextTick()
    expect((wrapper.get('#chat-model').element as HTMLButtonElement).disabled).toBe(true)
    expect(document.body.querySelector('[data-slot="dropdown-menu-radio-item"]')).toBeNull()
  })

  const uploadInput = (wrapper: ReturnType<typeof mount>) =>
    wrapper.get('#chat-attachments').element as HTMLInputElement

  async function pickFiles(wrapper: ReturnType<typeof mount>, ...files: File[]) {
    Object.defineProperty(uploadInput(wrapper), 'files', { value: files, configurable: true })
    await wrapper.get('#chat-attachments').trigger('change')
  }

  function mediaCatalog(entries: unknown[], extra: Record<string, unknown> = {}) {
    fetchMock.mockResolvedValue({ ok: true, json: async () => ({ models: entries, ...extra }) })
  }

  it('disables the upload control while no resolved model advertises media input', async () => {
    const store = useSessionStore()
    store.createSession()
    const wrapper = mount(ChatPanel)
    await vi.waitFor(() =>
      expect(wrapper.get('#chat-model').attributes('aria-label')).toBe('Model: Server default'),
    )

    expect(uploadInput(wrapper).disabled).toBe(true)
    const attachButton = wrapper.get('button[aria-label="Attach files"]').element as HTMLButtonElement
    expect(attachButton.disabled).toBe(true)
    // a type-less button in the composer <form> would default to submit and send the draft
    expect(attachButton.getAttribute('type')).toBe('button')
    await pickModel(wrapper, 'model-b')
    await nextTick()
    expect(uploadInput(wrapper).disabled).toBe(true)
    expect(
      (wrapper.get('button[aria-label="Attach files"]').element as HTMLButtonElement).disabled,
    ).toBe(true)
  })

  it('enables uploads with a per-kind accept when the selected model advertises audio input', async () => {
    mediaCatalog([{ id: 'audio-model', input_modalities: ['text', 'audio'] }])
    const store = useSessionStore()
    store.createSession()
    const wrapper = mount(ChatPanel)
    await vi.waitFor(() =>
      expect(wrapper.get('#chat-model').attributes('aria-label')).toBe('Model: Server default'),
    )
    expect(uploadInput(wrapper).disabled).toBe(true)

    await pickModel(wrapper, 'audio-model')
    await nextTick()

    expect(uploadInput(wrapper).disabled).toBe(false)
    expect(uploadInput(wrapper).getAttribute('accept')).toBe('audio/*')
  })

  it('renders picked files as Attachment chips with image previews and a working remove action', async () => {
    mediaCatalog([{ id: 'vision-model', input_modalities: ['text', 'image'] }], {
      active_model: 'vision-model',
    })
    const createObjectURL = vi.fn<() => string>(() => 'blob:preview')
    const revokeObjectURL = vi.fn<() => void>()
    const original = {
      create: Object.getOwnPropertyDescriptor(URL, 'createObjectURL'),
      revoke: Object.getOwnPropertyDescriptor(URL, 'revokeObjectURL'),
    }
    Object.defineProperty(URL, 'createObjectURL', { value: createObjectURL, configurable: true })
    Object.defineProperty(URL, 'revokeObjectURL', { value: revokeObjectURL, configurable: true })
    try {
      const store = useSessionStore()
      store.createSession()
      const wrapper = mount(ChatPanel)
      await vi.waitFor(() => expect(uploadInput(wrapper).disabled).toBe(false))

      await pickFiles(wrapper, new File(['abc'], 'diagram.png', { type: 'image/png' }))

      const chip = wrapper.get('[data-slot="attachment"]')
      expect(chip.get('[data-slot="attachment-media"] img').attributes('src')).toBe('blob:preview')
      expect(chip.text()).toContain('diagram.png')
      const remove = chip.get('button[aria-label="Remove diagram.png"]')
      // same reason: remove must not act as the form's implicit submit button
      expect(remove.attributes('type')).toBe('button')
      await remove.trigger('click')
      expect(wrapper.find('[data-slot="attachment"]').exists()).toBe(false)
      expect(revokeObjectURL).toHaveBeenCalledWith('blob:preview')
    } finally {
      for (const [name, descriptor] of [
        ['createObjectURL', original.create],
        ['revokeObjectURL', original.revoke],
      ] as const) {
        if (descriptor) Object.defineProperty(URL, name, descriptor)
        else delete (URL as unknown as Record<string, unknown>)[name]
      }
    }
  })

  it('gates server-default uploads on the active model entry and disables text-only selections', async () => {
    mediaCatalog(
      [
        { id: 'vision-model', input_modalities: ['text', 'image'] },
        { id: 'plain-model', input_modalities: ['text'] },
      ],
      { active_model: 'vision-model' },
    )
    const store = useSessionStore()
    store.createSession()
    const wrapper = mount(ChatPanel)
    await vi.waitFor(() => expect(uploadInput(wrapper).disabled).toBe(false))
    expect(uploadInput(wrapper).getAttribute('accept')).toBe('image/*')

    await pickModel(wrapper, 'plain-model')
    await nextTick()
    expect(uploadInput(wrapper).disabled).toBe(true)
  })

  it('rejects a pick of a disallowed kind with a message and never sends it', async () => {
    mediaCatalog([{ id: 'audio-model', input_modalities: ['text', 'audio'] }], {
      active_model: 'audio-model',
    })
    const store = useSessionStore()
    store.createSession()
    const wrapper = mount(ChatPanel)
    await vi.waitFor(() => expect(uploadInput(wrapper).disabled).toBe(false))

    await pickFiles(wrapper, new File(['abc'], 'diagram.png', { type: 'image/png' }))

    expect(wrapper.get('[role="alert"]').text()).toContain('"diagram.png"')
    expect(wrapper.find('button[aria-label="Remove diagram.png"]').exists()).toBe(false)
    expect(sendMessage).not.toHaveBeenCalled()
    await wrapper.get('textarea').setValue('hello')
    await wrapper.get('form').trigger('submit')
    expect(sendMessage).toHaveBeenCalledWith({ text: 'hello' })
  })

  it('rejects an oversized pick naming the file and sends several in-cap files as data-URI parts', async () => {
    mediaCatalog([{ id: 'audio-model', input_modalities: ['text', 'audio'] }], {
      active_model: 'audio-model',
      max_upload_bytes: 64,
    })
    const store = useSessionStore()
    store.createSession()
    const wrapper = mount(ChatPanel)
    await vi.waitFor(() => expect(uploadInput(wrapper).disabled).toBe(false))

    await pickFiles(wrapper, new File([new Uint8Array(65)], 'big.mp3', { type: 'audio/mpeg' }))
    expect(wrapper.get('[role="alert"]').text()).toContain('"big.mp3"')
    expect(wrapper.get('[role="alert"]').text()).toContain('64-byte')
    expect(sendMessage).not.toHaveBeenCalled()

    await pickFiles(
      wrapper,
      new File([new Uint8Array(10)], 'a.mp3', { type: 'audio/mpeg' }),
      new File([new Uint8Array(20)], 'b.mp3', { type: 'audio/mpeg' }),
    )
    expect(wrapper.find('[role="alert"]').exists()).toBe(false)
    await wrapper.get('textarea').setValue('look')
    await wrapper.get('form').trigger('submit')
    await vi.waitFor(() => expect(sendMessage).toHaveBeenCalledTimes(1))

    const sent = sendMessage.mock.calls[0]?.[0] as unknown as {
      text: string
      files: { type: string; url: string; mediaType: string; filename?: string }[]
    }
    expect(sent.text).toBe('look')
    expect(sent.files.map(({ filename }) => filename)).toEqual(['a.mp3', 'b.mp3'])
    expect(sent.files[0]?.type).toBe('file')
    expect(sent.files[0]?.url).toMatch(/^data:audio\/mpeg;base64,/)
  })

  it('skips the client size check when the catalog carries no usable cap', async () => {
    mediaCatalog([{ id: 'audio-model', input_modalities: ['text', 'audio'] }], {
      active_model: 'audio-model',
      max_upload_bytes: '5242880',
    })
    const store = useSessionStore()
    store.createSession()
    const wrapper = mount(ChatPanel)
    await vi.waitFor(() => expect(uploadInput(wrapper).disabled).toBe(false))

    await pickFiles(wrapper, new File([new Uint8Array(1000)], 'big.mp3', { type: 'audio/mpeg' }))

    expect(wrapper.find('[role="alert"]').exists()).toBe(false)
    await wrapper.get('textarea').setValue('look')
    await wrapper.get('form').trigger('submit')
    await vi.waitFor(() => expect(sendMessage).toHaveBeenCalledTimes(1))
    const sent = sendMessage.mock.calls[0]?.[0] as unknown as { files?: unknown[] }
    expect(sent.files).toHaveLength(1)
  })

  it('clears pending attachments when the model selection changes', async () => {
    mediaCatalog(
      [
        { id: 'audio-model', input_modalities: ['text', 'audio'] },
        { id: 'text-model', input_modalities: ['text'] },
      ],
      { active_model: 'text-model', max_upload_bytes: 64 },
    )
    const store = useSessionStore()
    await store.getSessions()
    store.createSession()
    const wrapper = mount(ChatPanel)
    await vi.waitFor(() => expect(uploadInput(wrapper).disabled).toBe(true))
    await store.updateSession({ ...store.activeSession!, model: 'audio-model' })
    await vi.waitFor(() => expect(uploadInput(wrapper).disabled).toBe(false))
    await pickFiles(wrapper, new File([new Uint8Array(10)], 'a.mp3', { type: 'audio/mpeg' }))
    await vi.waitFor(() =>
      expect(wrapper.find('button[aria-label="Remove a.mp3"]').exists()).toBe(true),
    )

    await store.updateSession({ ...store.activeSession!, model: 'text-model' })
    await vi.waitFor(() =>
      expect(wrapper.find('button[aria-label="Remove a.mp3"]').exists()).toBe(false),
    )
    await wrapper.get('textarea').setValue('look')
    await wrapper.get('form').trigger('submit')
    expect(sendMessage).toHaveBeenCalledWith({ text: 'look' })
  })

  it('renders image, audio, and filename fallback attachments in user messages', async () => {
    const store = useSessionStore()
    store.createSession()
    store.updateMessages([
      {
        id: 'u',
        role: 'user',
        parts: [
          { type: 'text', text: 'look' },
          {
            type: 'file',
            url: 'data:image/png;base64,QUJD',
            mediaType: 'image/png',
            filename: 'diagram.png',
          },
          {
            type: 'file',
            url: 'data:audio/mpeg;base64,QUJD',
            mediaType: 'audio/mpeg',
            filename: 'a.mp3',
          },
          {
            type: 'file',
            url: 'data:application/pdf;base64,QUJD',
            mediaType: 'application/pdf',
            filename: 'report.pdf',
          },
        ],
      },
    ] as unknown as UIMessage[])
    messages.value = store.activeSession?.messages ?? []
    const wrapper = mount(ChatPanel)
    await vi.waitFor(() => expect(wrapper.find('[data-role="user"] img').exists()).toBe(true))

    expect(wrapper.get('[data-role="user"] img').attributes('src')).toBe(
      'data:image/png;base64,QUJD',
    )
    expect(wrapper.get('[data-role="user"] img').attributes('alt')).toBe('diagram.png')
    const audio = wrapper.get('[data-role="user"] audio')
    expect(audio.attributes('controls')).toBeDefined()
    expect(audio.attributes('src')).toBe('data:audio/mpeg;base64,QUJD')
    expect(wrapper.get('[data-role="user"]').text()).toContain('report.pdf')
  })

  it('cleans reasoning metadata before sending chat history', () => {
    mount(ChatPanel)

    const request = transportOptions.prepareSendMessagesRequest?.({
      id: 'chat',
      messages: [
        {
          id: 'assistant',
          role: 'assistant',
          parts: [
            {
              type: 'reasoning',
              text: 'private',
              id: 'reasoning-1',
              providerMetadata: { provider: 'test' },
              state: 'done',
            },
          ],
        },
      ],
      trigger: 'submit-message',
      messageId: 'message',
    })

    expect(request?.body).toEqual({
      id: 'chat',
      messages: [
        {
          id: 'assistant',
          role: 'assistant',
          parts: [{ type: 'reasoning', text: 'private' }],
        },
      ],
      trigger: 'submit-message',
      messageId: 'message',
    })
  })

  it('renders valid session metrics from the data stream in the context usage popover', async () => {
    const wrapper = mount(ChatPanel)
    chatOptions.onData?.({
      type: 'data-session-metrics',
      data: { input_tokens: 4, output_tokens: 3, cache_read_tokens: 2, total_tokens: 7 },
    })
    await nextTick()

    const details = wrapper.get('[aria-label="Chat metadata"]')
    expect(details.text()).toContain('Context usageUnavailable')
    expect(details.text()).toContain('Prompt tokens4')
    expect(details.text()).toContain('Completion3')
    expect(details.text()).toContain('Cache read2')
    expect(details.text()).toContain('7 / Unavailable')
  })
  it.each([
    { input_tokens: 4, output_tokens: 3, cache_read_tokens: 2 },
    { input_tokens: 4, output_tokens: '3', cache_read_tokens: 2, total_tokens: 7 },
    { input_tokens: 4, output_tokens: 3, cache_read_tokens: 2, total_tokens: Infinity },
    null,
  ])('ignores incomplete or invalid session metrics payloads', (data) => {
    const wrapper = mount(ChatPanel)
    chatOptions.onData?.({ type: 'data-session-metrics', data })

    const details = wrapper.get('[aria-label="Chat metadata"]')
    expect(details.text()).toContain('Prompt tokens0')
    expect(details.text()).toContain('0 / Unavailable')
  })
  it('percent-scales the context ring from the catalog window and toggles its popover', async () => {
    const store = useSessionStore()
    store.createSession()
    const wrapper = mount(ChatPanel)
    await vi.waitFor(() =>
      expect(wrapper.get('#chat-model').attributes('aria-label')).toBe('Model: Server default'),
    )
    await pickModel(wrapper, 'model-a')
    chatOptions.onData?.({
      type: 'data-session-metrics',
      data: { input_tokens: 2000, output_tokens: 48, cache_read_tokens: 1200, total_tokens: 2048 },
    })
    await nextTick()

    const ring = wrapper.get('[aria-controls="context-usage-popover"]')
    expect(ring.attributes('aria-label')).toBe('Context usage 25%')
    expect(ring.attributes('aria-expanded')).toBe('false')
    const details = wrapper.get('[aria-label="Chat metadata"]')
    expect(details.text()).toContain('25%')
    expect(details.text()).toContain('2048 / 8192')

    await ring.trigger('click')
    expect(ring.attributes('aria-expanded')).toBe('true')
  })
  it('renders prompts and sends trimmed input', async () => {
    const wrapper = mount(ChatPanel)
    await wrapper.get('textarea').setValue('  Hello  ')
    await wrapper.get('form').trigger('submit')
    expect(sendMessage).toHaveBeenCalledWith({ text: 'Hello' })
  })

  it('hydrates an existing session and creates an empty session when needed', async () => {
    // prior mounts hydrate async and can persist an auto-created session after their test ends
    await new Promise((resolve) => setTimeout(resolve, 0))
    const database = new SessionDatabase()
    await database.clear()
    await database.create({
      id: 'saved',
      title: 'Saved chat',
      messages: [{ id: 'a', role: 'assistant', parts: [{ type: 'text', text: 'saved' }] }],
    })
    setActivePinia(createPinia())
    const savedStore = useSessionStore()
    const savedWrapper = mount(ChatPanel)
    await vi.waitFor(() => expect(savedStore.activeSession?.id).toBe('saved'))
    expect(messages.value).toEqual(savedStore.activeSession?.messages)
    expect(savedWrapper.exists()).toBe(true)

    await database.clear()
    messages.value = []
    setActivePinia(createPinia())
    const emptyStore = useSessionStore()
    mount(ChatPanel)
    await vi.waitFor(() => expect(emptyStore.activeSession).not.toBeNull())
    expect(emptyStore.activeSession?.messages).toEqual([])
  })

  it('synchronizes in-memory messages when hydration creates a session', async () => {
    messages.value = [{ id: 'saved', role: 'assistant', parts: [{ type: 'text', text: 'saved' }] }]
    const store = useSessionStore()
    mount(ChatPanel)

    await vi.waitFor(() => expect(store.activeSession?.messages).toEqual(messages.value))
  })

  it('clears an in-flight exchange when switching sessions', async () => {
    const store = useSessionStore()
    const first = store.createSession()
    const second = store.createSession()
    store.selectSession(first.id)
    const wrapper = mount(ChatPanel)
    await wrapper.get('textarea').setValue('prompt')
    await wrapper.get('form').trigger('submit')
    messages.value = [
      { id: 'u', role: 'user', parts: [{ type: 'text', text: 'prompt' }] },
      { id: 'a', role: 'assistant', parts: [{ type: 'text', text: 'answer' }] },
    ] as UIMessage[]
    status.value = 'streaming'
    await nextTick()
    store.selectSession(second.id)
    await nextTick()

    status.value = 'ready'
    await nextTick()

    expect(store.activeSessionId).toBe(second.id)
    expect(first.messages).toEqual([])
    expect(stop).toHaveBeenCalled()
    expect(clearError).toHaveBeenCalled()
    expect(wrapper.get('textarea').element.value).toBe('')
  })

  it.each(['', '   ', '\n\t'])('does not submit a blank prompt: %j', async (prompt) => {
    const wrapper = mount(ChatPanel)
    await wrapper.get('textarea').setValue(prompt)
    await wrapper.get('form').trigger('submit')

    expect(sendMessage).not.toHaveBeenCalled()
  })

  it('does not submit while chat is busy', async () => {
    status.value = 'streaming'
    const wrapper = mount(ChatPanel)
    await wrapper.get('textarea').setValue('prompt')
    await wrapper.get('form').trigger('submit')

    expect(sendMessage).not.toHaveBeenCalled()
  })

  it('clears the error before retrying', async () => {
    error.value = new Error('failed')
    const wrapper = mount(ChatPanel)
    const retry = wrapper.findAll('button').find((button) => button.text() === 'Retry')
    expect(retry).toBeDefined()
    await retry!.trigger('click')

    expect(clearError).toHaveBeenCalled()
  })

  it('contains a long error while keeping its inset and Retry action visible', () => {
    const longError = `Request failed for https://example.com/${'unbroken'.repeat(30)}`
    error.value = new Error(longError)
    const wrapper = mount(ChatPanel)

    const alert = wrapper.get('[role="alert"]')
    const description = alert.get('[data-slot="alert-description"]')
    const message = description.get('span')
    const retry = description.get('button')

    expect(alert.classes()).toEqual(expect.arrayContaining(['mx-5', 'w-auto', 'sm:mx-8']))
    expect(alert.classes()).not.toContain('w-full')
    expect(description.classes()).toEqual(expect.arrayContaining(['min-w-0', 'flex-wrap']))
    expect(message.text()).toBe(longError)
    expect(message.classes()).toEqual(expect.arrayContaining(['min-w-0', 'flex-1', 'break-words']))
    expect(retry.text()).toBe('Retry')
    expect(retry.classes()).toContain('shrink-0')
  })

  it('shows fallback error text in the contained alert', () => {
    error.value = new Error('')
    const wrapper = mount(ChatPanel)

    expect(wrapper.get('[role="alert"]').text()).toContain('Something went wrong. Try again.')
    expect(wrapper.get('[role="alert"] button').text()).toBe('Retry')
  })

  it('shows the human detail line when a server 413 outran a missing client cap', () => {
    error.value = new Error(
      JSON.stringify({
        type: 'file_too_large',
        title: 'File too large',
        status: 413,
        detail: 'big.mp3 exceeds the 5242880-byte upload limit',
      }),
    )
    const wrapper = mount(ChatPanel)

    const alert = wrapper.get('[role="alert"]')
    expect(alert.text()).toContain('big.mp3 exceeds the 5242880-byte upload limit')
    expect(alert.text()).not.toContain('file_too_large')
  })

  it('regenerates after clearing a chat error', async () => {
    error.value = new Error('failed')
    const wrapper = mount(ChatPanel)
    const retry = wrapper.findAll('button').find((button) => button.text() === 'Retry')
    await retry!.trigger('click')

    expect(clearError).toHaveBeenCalled()
    expect(regenerate).toHaveBeenCalled()
    expect(sendMessage).not.toHaveBeenCalled()
  })
  it('renders conversation tool activity and stop action', async () => {
    const store = useSessionStore()
    store.createSession()
    store.updateMessages([
      {
        id: 'a',
        role: 'assistant',
        parts: [
          { type: 'tool-x', state: 'output-error', toolCallId: 'x', errorText: 'no' },
          { type: 'text', text: 'done' },
        ],
      },
    ] as unknown as UIMessage[])
    messages.value = store.activeSession?.messages ?? []
    status.value = 'streaming'
    const wrapper = mount(ChatPanel)
    await nextTick()
    expect(wrapper.text()).toContain('Failed to run x')
    await wrapper.get('[aria-label="Stop generating"]').trigger('click')
    expect(stop).toHaveBeenCalled()
  })

  it('renders streaming reasoning as an open Thinking row and hides the busy line', async () => {
    status.value = 'streaming'
    messages.value = [
      { id: 'u1', role: 'user', parts: [{ type: 'text', text: 'q' }] },
      { id: 'a1', role: 'assistant', parts: [{ type: 'reasoning', text: 'because', state: 'streaming' }] },
    ]
    const wrapper = mount(ChatPanel)
    await vi.waitFor(() =>
      expect(wrapper.find('[data-testid="reasoning-row"]').exists()).toBe(true),
    )
    const trigger = wrapper.get('[data-testid="reasoning-row"] [data-slot="trace-collapsible-trigger"]')
    expect(trigger.attributes('aria-expanded')).toBe('true')
    expect(wrapper.text()).toContain('Thinking')
    expect(wrapper.text()).not.toContain('Signal is thinking')
  })

  it('keeps a reasoning row collapsed when the person closes it mid-stream, through the done transition', async () => {
    status.value = 'streaming'
    messages.value = [
      { id: 'a1', role: 'assistant', parts: [{ type: 'reasoning', text: 'because', state: 'streaming' }] },
    ]
    const wrapper = mount(ChatPanel)
    await vi.waitFor(() =>
      expect(wrapper.find('[data-testid="reasoning-row"]').exists()).toBe(true),
    )
    const selector = '[data-testid="reasoning-row"] [data-slot="trace-collapsible-trigger"]'
    await wrapper.get(selector).trigger('click')
    await nextTick()
    expect(wrapper.get(selector).attributes('aria-expanded')).toBe('false')
    const first = messages.value[0] as { id: string; role: string; parts: unknown[] }
    messages.value[0] = { ...first, parts: [{ type: 'reasoning', text: 'because', state: 'done' }] }
    status.value = 'ready'
    await nextTick()
    expect(wrapper.get(selector).attributes('aria-expanded')).toBe('false')
    expect(wrapper.text()).toContain('Thought')
  })

  it('collapses finished or stateless reasoning to a Thought row', async () => {
    messages.value = [
      { id: 'a1', role: 'assistant', parts: [{ type: 'reasoning', text: 'because' }] },
    ]
    const wrapper = mount(ChatPanel)
    await vi.waitFor(() =>
      expect(wrapper.find('[data-testid="reasoning-row"]').exists()).toBe(true),
    )
    expect(wrapper.text()).toContain('Thought')
    expect(
      wrapper.get('[data-testid="reasoning-row"] [data-slot="trace-collapsible-trigger"]').attributes(
        'aria-expanded',
      ),
    ).toBe('false')
    await wrapper
      .get('[data-testid="reasoning-row"] [data-slot="trace-collapsible-trigger"]')
      .trigger('click')
    expect(wrapper.text()).toContain('because')
  })

  it('keeps a reasoning toggle through streamed appends without remounting the row', async () => {
    messages.value = [
      { id: 'a1', role: 'assistant', parts: [{ type: 'reasoning', text: 'because', state: 'done' }] },
    ]
    const wrapper = mount(ChatPanel)
    await vi.waitFor(() =>
      expect(wrapper.find('[data-testid="reasoning-row"]').exists()).toBe(true),
    )
    const selector = '[data-testid="reasoning-row"] [data-slot="trace-collapsible-trigger"]'
    await wrapper.get(selector).trigger('click')
    await nextTick()
    expect(wrapper.get(selector).attributes('aria-expanded')).toBe('true')
    const before = wrapper.get(selector).element
    const first = messages.value[0] as { id: string; role: string; parts: unknown[] }
    messages.value[0] = { ...first, parts: [...first.parts, { type: 'text', text: 'streamed' }] }
    status.value = 'streaming'
    await nextTick()
    expect(wrapper.get(selector).element).toBe(before)
    expect(wrapper.get(selector).attributes('aria-expanded')).toBe('true')
    expect(wrapper.text()).toContain('streamed')
  })

  it('keeps the Signal is thinking line while busy without a streaming reasoning row', async () => {
    status.value = 'streaming'
    messages.value = [
      { id: 'a1', role: 'assistant', parts: [{ type: 'text', text: 'a' }] },
    ]
    const wrapper = mount(ChatPanel)
    await vi.waitFor(() => expect(wrapper.text()).toContain('Signal is thinking'))
  })

  it('clears reasoning toggles when the session switches', async () => {
    const store = useSessionStore()
    const first = store.createSession()
    store.updateMessages([
      { id: 'a1', role: 'assistant', parts: [{ type: 'reasoning', text: 'because', state: 'done' }] },
    ] as unknown as UIMessage[])
    messages.value = store.activeSession?.messages ?? []
    const wrapper = mount(ChatPanel)
    await vi.waitFor(() =>
      expect(wrapper.find('[data-testid="reasoning-row"]').exists()).toBe(true),
    )
    const selector = '[data-testid="reasoning-row"] [data-slot="trace-collapsible-trigger"]'
    await wrapper.get(selector).trigger('click')
    await nextTick()
    expect(wrapper.get(selector).attributes('aria-expanded')).toBe('true')

    const second = store.createSession()
    store.selectSession(first.id)
    await nextTick()
    store.selectSession(second.id)
    await nextTick()
    store.selectSession(first.id)
    await nextTick()

    expect(wrapper.get(selector).attributes('aria-expanded')).toBe('false')
  })

  it('does not persist a stopped exchange if status later becomes ready', async () => {
    const store = useSessionStore()
    store.createSession()
    const wrapper = mount(ChatPanel)
    await wrapper.get('textarea').setValue('prompt')
    await wrapper.get('form').trigger('submit')
    status.value = 'streaming'
    await nextTick()
    await wrapper.get('[aria-label="Stop generating"]').trigger('click')
    messages.value = [
      { id: 'u', role: 'user', parts: [{ type: 'text', text: 'prompt' }] },
      { id: 'a', role: 'assistant', parts: [{ type: 'text', text: 'partial' }] },
    ]
    status.value = 'ready'
    await nextTick()

    expect(store.activeSession?.messages).toEqual([])
  })

  it('renders assistant Markdown while keeping user text plain and safe', async () => {
    const store = useSessionStore()
    store.createSession()
    store.updateMessages([
      {
        id: 'u',
        role: 'user',
        parts: [{ type: 'text', text: '**literal** <script>alert(1)</script>' }],
      },
      {
        id: 'a',
        role: 'assistant',
        parts: [{ type: 'text', text: '# Answer\n\n**safe** and [link](https://example.com)' }],
      },
    ] as unknown as UIMessage[])
    messages.value = store.activeSession?.messages ?? []

    const wrapper = mount(ChatPanel)
    await nextTick()

    expect(wrapper.get('[data-role="assistant"] h1').text()).toBe('Answer')
    expect(wrapper.get('[data-role="assistant"] strong').text()).toBe('safe')
    expect(wrapper.get('[data-role="assistant"] a').attributes('href')).toBe('https://example.com')
    expect(wrapper.get('[data-role="user"] p:last-child').text()).toBe(
      '**literal** <script>alert(1)</script>',
    )
    expect(wrapper.find('[data-role="user"] h1').exists()).toBe(false)
    expect(wrapper.find('[data-role="user"] script').exists()).toBe(false)
  })

  it('sanitizes assistant XSS without changing persisted Markdown source', async () => {
    const store = useSessionStore()
    const session = store.createSession()
    const source = '**safe** <img src=x onerror="alert(1)"> [bad](javascript:alert(1))'
    store.updateMessages([
      { id: 'u', role: 'user', parts: [{ type: 'text', text: 'prompt' }] },
      { id: 'a', role: 'assistant', parts: [{ type: 'text', text: source }] },
    ] as unknown as UIMessage[])
    await store.updateSession({ ...session, messages: [...session.messages] })
    messages.value = store.activeSession?.messages ?? []

    const wrapper = mount(ChatPanel)
    await nextTick()

    const assistant = wrapper.get('[data-role="assistant"]')
    expect(assistant.find('img[onerror]').exists()).toBe(false)
    expect(assistant.find('a[href^="javascript:"]').exists()).toBe(false)
    expect(assistant.text()).toContain('safe')
    const stored = await new SessionDatabase().read(session.id)
    expect(stored?.messages[1]?.parts[0]).toEqual({ type: 'text', text: source })
    expect(JSON.stringify(stored?.messages)).not.toContain('<strong>')
  })

  it('persists only text from a completed ready exchange', async () => {
    const store = useSessionStore()
    store.createSession()
    const wrapper = mount(ChatPanel)
    await wrapper.get('textarea').setValue(' prompt ')
    await wrapper.get('form').trigger('submit')
    messages.value = [
      { id: 'u', role: 'user', parts: [{ type: 'text', text: 'prompt' }] },
      {
        id: 'a',
        role: 'assistant',
        parts: [
          { type: 'reasoning', text: 'hidden' },
          { type: 'tool-x', state: 'output-available' },
          { type: 'text', text: 'answer' },
        ],
      },
    ]
    status.value = 'streaming'
    await nextTick()
    status.value = 'ready'
    await nextTick()
    await nextTick()
    expect(store.activeSession?.messages[store.activeSession.messages.length - 2]?.parts).toEqual([
      { type: 'text', text: 'prompt' },
    ])
    expect(store.activeSession?.messages[store.activeSession.messages.length - 1]?.parts).toEqual([
      { type: 'text', text: 'answer' },
    ])
  })

  it('updates the active session after a successful completion', async () => {
    const store = useSessionStore()
    store.createSession()
    const updateSession = vi.spyOn(store, 'updateSession')
    const wrapper = mount(ChatPanel)
    await wrapper.get('textarea').setValue('prompt')
    await wrapper.get('form').trigger('submit')
    messages.value = [
      { id: 'u', role: 'user', parts: [{ type: 'text', text: 'prompt' }] },
      { id: 'a', role: 'assistant', parts: [{ type: 'text', text: 'answer' }] },
    ]
    status.value = 'streaming'
    await nextTick()
    status.value = 'ready'
    await nextTick()
    await nextTick()
    expect(updateSession).toHaveBeenCalledTimes(1)
    expect(updateSession).toHaveBeenCalledWith({
      id: store.activeSession?.id,
      title: 'New chat',
      messages: [
        { id: 'u', role: 'user', parts: [{ type: 'text', text: 'prompt' }] },
        { id: 'a', role: 'assistant', parts: [{ type: 'text', text: 'answer' }] },
      ],
    })
  })

  it('persists completed messages to IndexedDB after chat completion', async () => {
    const store = useSessionStore()
    const session = store.createSession()
    const wrapper = mount(ChatPanel)
    await wrapper.get('textarea').setValue('prompt')
    await wrapper.get('form').trigger('submit')
    messages.value = [
      { id: 'u', role: 'user', parts: [{ type: 'text', text: 'prompt' }] },
      { id: 'a', role: 'assistant', parts: [{ type: 'text', text: 'answer' }] },
    ]
    status.value = 'streaming'
    await nextTick()
    status.value = 'ready'
    await nextTick()
    await nextTick()

    const stored = await new SessionDatabase().read(session.id)
    expect(stored?.messages).toEqual([
      { id: 'u', role: 'user', parts: [{ type: 'text', text: 'prompt' }] },
      { id: 'a', role: 'assistant', parts: [{ type: 'text', text: 'answer' }] },
    ])
  })

  it('persists a sanitized payload despite transient parts before ready', async () => {
    const store = useSessionStore()
    store.createSession()
    const updateSession = vi.spyOn(store, 'updateSession')
    const wrapper = mount(ChatPanel)
    await wrapper.get('textarea').setValue('prompt')
    await wrapper.get('form').trigger('submit')
    messages.value = [
      {
        id: 'u',
        role: 'user',
        parts: [
          { type: 'text', text: 'prompt' },
          { type: 'reasoning', text: 'ignored' },
        ],
      },
      {
        id: 'a',
        role: 'assistant',
        parts: [
          { type: 'tool-x', state: 'output-available' },
          { type: 'text', text: 'answer' },
        ],
      },
    ]
    status.value = 'streaming'
    await nextTick()
    messages.value = [
      { id: 'u', role: 'user', parts: [{ type: 'text', text: 'prompt' }] },
      {
        id: 'a',
        role: 'assistant',
        parts: [
          { type: 'reasoning', text: 'ignored' },
          { type: 'tool-x', state: 'output-available' },
          { type: 'text', text: 'answer' },
        ],
      },
    ]
    status.value = 'ready'
    await nextTick()
    await nextTick()
    expect(updateSession).toHaveBeenCalledWith(
      expect.objectContaining({
        messages: [
          expect.objectContaining({ role: 'user', parts: [{ type: 'text', text: 'prompt' }] }),
          expect.objectContaining({ role: 'assistant', parts: [{ type: 'text', text: 'answer' }] }),
        ],
      }),
    )
  })

  it('does not persist an unrelated or incomplete ready state', async () => {
    const store = useSessionStore()
    store.createSession()
    const wrapper = mount(ChatPanel)
    await wrapper.get('textarea').setValue('prompt')
    await wrapper.get('form').trigger('submit')
    messages.value = [{ id: 'other', role: 'user', parts: [{ type: 'text', text: 'other' }] }]
    status.value = 'streaming'
    await nextTick()
    status.value = 'ready'
    await nextTick()
    expect(store.activeSession?.messages).toEqual([])
  })

  it('does not duplicate a tracked exchange on repeated ready status', async () => {
    const store = useSessionStore()
    store.createSession()
    const updateSession = vi.spyOn(store, 'updateSession')
    const wrapper = mount(ChatPanel)
    await wrapper.get('textarea').setValue('prompt')
    await wrapper.get('form').trigger('submit')
    messages.value = [
      { id: 'u', role: 'user', parts: [{ type: 'text', text: 'prompt' }] },
      { id: 'a', role: 'assistant', parts: [{ type: 'text', text: 'answer' }] },
    ]

    status.value = 'streaming'
    await nextTick()
    status.value = 'ready'
    await nextTick()
    await nextTick()
    status.value = 'streaming'
    await nextTick()
    status.value = 'ready'
    await nextTick()

    expect(updateSession).toHaveBeenCalledTimes(1)
    expect(store.activeSession?.messages).toHaveLength(2)
  })

  it('renders delegated specialist data without adding transient state to messages', async () => {
    await new SessionDatabase().create({
      id: 'transient-test',
      title: 'Transient test',
      messages: [{ id: 'u', role: 'user', parts: [{ type: 'text', text: 'go' }] }],
    })
    const wrapper = mount(ChatPanel)
    messages.value = [
      { id: 'u', role: 'user', parts: [{ type: 'text', text: 'go' }] },
      { id: 'a', role: 'assistant', parts: [{ type: 'text', text: 'answer' }] },
    ]
    chatOptions.onData?.({
      type: 'data-delegated-specialist',
      data: {
        specialist: 'web_research',
        invocation_id: 'first',
        event: 'start',
        model: 'web-model',
        context_size: 8192,
      },
    })
    chatOptions.onData?.({
      type: 'data-delegated-specialist',
      data: {
        specialist: 'web_research',
        invocation_id: 'first',
        event: 'text',
        text: 'live research',
      },
    })
    chatOptions.onData?.({
      type: 'data-delegated-specialist',
      data: {
        specialist: 'web_research',
        invocation_id: 'first',
        event: 'complete',
        input_tokens: 5,
        output_tokens: 2,
        cache_read_tokens: 1,
        total_tokens: 7,
      },
    })
    await nextTick()

    expect(wrapper.findAll('[data-specialist="web_research"]')).toHaveLength(1)
    // 009: the run streams as rows of the assistant reply it belongs to, never a separate region
    const assistantReply = wrapper.get('[data-role="assistant"]')
    expect(assistantReply.get('[data-specialist="web_research"]').text()).toContain('live research')
    expect(
      assistantReply.get('[data-specialist="web_research"]').element.previousElementSibling,
    ).toBeNull()
    expect(wrapper.find('[data-layout-region="specialist-aside"]').exists()).toBe(false)
    expect(wrapper.find('aside').exists()).toBe(false)
    expect(messages.value).not.toContainEqual(expect.objectContaining({ id: 'live research' }))
    expect(await new SessionDatabase().read('transient-test')).toEqual({
      id: 'transient-test',
      title: 'Transient test',
      messages: [{ id: 'u', role: 'user', parts: [{ type: 'text', text: 'go' }] }],
    })
    wrapper.unmount()
  })

  it('rejects malformed specialist events without changing the current snapshot', async () => {
    messages.value = [
      { id: 'u', role: 'user', parts: [{ type: 'text', text: 'go' }] },
      { id: 'a', role: 'assistant', parts: [{ type: 'text', text: 'answer' }] },
    ]
    const wrapper = mount(ChatPanel)
    chatOptions.onData?.({
      type: 'data-delegated-specialist',
      data: {
        specialist: 'web_research',
        invocation_id: 'valid',
        event: 'start',
        model: 'web-model',
        context_size: 8192,
      },
    })
    await nextTick()

    chatOptions.onData?.({
      type: 'data-delegated-specialist',
      data: {
        specialist: 'web_research',
        invocation_id: 'invalid',
        event: 'start',
        model: 'web-model',
      },
    })
    await nextTick()

    const panels = wrapper.findAll('[data-specialist="web_research"]')
    expect(panels).toHaveLength(1)
    expect(panels[0]?.text()).toContain('Web research')
    expect(panels[0]?.text()).toContain('Input: Unavailable')
  })

  it('cancels specialist panels on stop and clears them on session changes', async () => {
    messages.value = [
      { id: 'u', role: 'user', parts: [{ type: 'text', text: 'go' }] },
      { id: 'a', role: 'assistant', parts: [{ type: 'text', text: 'answer' }] },
    ]
    const store = useSessionStore()
    const first = store.createSession()
    const second = store.createSession()
    store.selectSession(first.id)
    const wrapper = mount(ChatPanel)
    chatOptions.onData?.({
      type: 'data-delegated-specialist',
      data: {
        specialist: 'shopping',
        invocation_id: 'custom-1',
        event: 'start',
        model: 'custom-model',
        context_size: 4096,
      },
    })
    await nextTick()

    await wrapper.get('textarea').setValue('prompt')
    status.value = 'streaming'
    await nextTick()
    await wrapper.get('[aria-label="Stop generating"]').trigger('click')
    await nextTick()
    const assistantReply = wrapper.get('[data-role="assistant"]')
    expect(assistantReply.text()).toContain('Shopping')
    expect(assistantReply.text()).toContain('cancelled')
    expect(wrapper.find('aside').exists()).toBe(false)

    chatOptions.onData?.({
      type: 'data-delegated-specialist',
      data: {
        specialist: 'web_research',
        invocation_id: 'web-1',
        event: 'start',
        model: 'web-model',
        context_size: 8192,
      },
    })
    await nextTick()
    store.selectSession(second.id)
    await nextTick()

    expect(wrapper.find('[data-specialist]').exists()).toBe(false)
  })

  it('renders repeated same-specialist invocations as separate transient panels', async () => {
    messages.value = [
      { id: 'u', role: 'user', parts: [{ type: 'text', text: 'go' }] },
      { id: 'a', role: 'assistant', parts: [{ type: 'text', text: 'answer' }] },
    ]
    const wrapper = mount(ChatPanel)
    for (const invocation_id of ['first', 'second']) {
      chatOptions.onData?.({
        type: 'data-delegated-specialist',
        data: {
          specialist: 'web_research',
          invocation_id,
          event: 'start',
          model: 'web-model',
          context_size: 8192,
        },
      })
      chatOptions.onData?.({
        type: 'data-delegated-specialist',
        data: {
          specialist: 'web_research',
          invocation_id,
          event: 'complete',
          input_tokens: invocation_id === 'first' ? 2 : 7,
          output_tokens: 1,
          cache_read_tokens: 0,
          total_tokens: invocation_id === 'first' ? 3 : 8,
        },
      })
    }
    await nextTick()

    const assistantReply = wrapper.get('[data-role="assistant"]')
    expect(assistantReply.findAll('[data-specialist]')).toHaveLength(2)
    expect(assistantReply.text()).toContain('Input: 2')
    expect(assistantReply.text()).toContain('Input: 7')
    expect(JSON.stringify(messages.value)).not.toContain('web-model')
  })

  it('pins a completed delegated run to the same assistant reply it streamed into', async () => {
    const store = useSessionStore()
    store.createSession()
    messages.value = [
      { id: 'u', role: 'user', parts: [{ type: 'text', text: 'go' }] },
      { id: 'a', role: 'assistant', parts: [{ type: 'text', text: 'answer' }] },
    ]
    const wrapper = mount(ChatPanel)
    await wrapper.get('textarea').setValue('go')
    await wrapper.get('form').trigger('submit')
    chatOptions.onData?.({
      type: 'data-delegated-specialist',
      data: {
        specialist: 'web_research',
        invocation_id: 'first',
        event: 'start',
        model: 'web-model',
        context_size: 8192,
      },
    })
    await nextTick()
    expect(wrapper.findAll('[data-role="assistant"] [data-specialist="web_research"]')).toHaveLength(
      1,
    ) // live

    status.value = 'streaming'
    await nextTick()
    status.value = 'ready'
    await nextTick()
    await nextTick()

    // pinned under the same reply id the live run streamed into: same rows, no relocation
    expect(wrapper.findAll('[data-role="assistant"] [data-specialist="web_research"]')).toHaveLength(
      1,
    )
    wrapper.unmount()
  })

  // EC-1 sequential-pin and EC-4 regenerate-drop stay untestable here: the mocked Chat.messages
  // getter hands over a plain array, so the rendered thread freezes after first render and any
  // later SDK thread growth/replacement (the mid-stream state these flows depend on) never renders.
  it('persists file parts through completion and re-renders them after reload', async () => {
    const store = useSessionStore()
    const session = store.createSession()
    const wrapper = mount(ChatPanel)
    await wrapper.get('textarea').setValue('look')
    await wrapper.get('form').trigger('submit')
    messages.value = [
      {
        id: 'u',
        role: 'user',
        parts: [
          { type: 'text', text: 'look' },
          {
            type: 'file',
            url: 'data:audio/mpeg;base64,QUJD',
            mediaType: 'audio/mpeg',
            filename: 'a.mp3',
          },
        ],
      },
      { id: 'a', role: 'assistant', parts: [{ type: 'text', text: 'seen' }] },
    ]
    status.value = 'streaming'
    await nextTick()
    status.value = 'ready'
    await nextTick()
    await nextTick()

    const stored = await new SessionDatabase().read(session.id)
    expect(stored?.messages[0]?.parts).toEqual([
      { type: 'text', text: 'look' },
      {
        type: 'file',
        url: 'data:audio/mpeg;base64,QUJD',
        mediaType: 'audio/mpeg',
        filename: 'a.mp3',
      },
    ])
    wrapper.unmount()

    messages.value = []
    setActivePinia(createPinia())
    // The mock Chat holds messages non-reactively (like a first render), so mirror ChatPanel's
    // hydration assignment before mounting instead of relying on a post-assignment re-render.
    messages.value = (await new SessionDatabase().read(session.id))!.messages
    const rehydratedWrapper = mount(ChatPanel)
    await vi.waitFor(() =>
      expect(rehydratedWrapper.find('[data-role="user"] audio').exists()).toBe(true),
    )
  })

  // Questions form: the orchestrator's questions tool part, answered as a normal user message.
  const askUser = (state: 'input-available' | 'output-available' = 'output-available') => ({
    type: 'tool-ask_user_questions',
    toolCallId: 'c1',
    state,
    input: { known: 'a mouse', missing: 'hand' },
    output: {
      kind: 'ask_user_questions',
      title: 'To refine my advice',
      intro: '',
      questions: [{ question: 'Left or right handed?', options: ['Left', 'Right'] }],
      submit_label: 'Validate my preferences',
    },
  })

  it('sends the answers as the next user message', async () => {
    useSessionStore().createSession()
    messages.value = [
      { id: 'u1', role: 'user', parts: [{ type: 'text', text: 'a mouse' }] },
      { id: 'a1', role: 'assistant', parts: [askUser()] },
    ]
    const wrapper = mount(ChatPanel)
    await nextTick()

    await wrapper.get('[role="radio"]').trigger('click')
    await wrapper.get('button[type="submit"]').trigger('submit')
    await wrapper.get('[data-testid="ask-user-form"] form').trigger('submit')

    expect(sendMessage).toHaveBeenCalledWith({ text: '1. Left or right handed?: Left' })
  })

  it('shows an answered batch read-only', async () => {
    useSessionStore().createSession()
    messages.value = [
      { id: 'u1', role: 'user', parts: [{ type: 'text', text: 'a mouse' }] },
      { id: 'a1', role: 'assistant', parts: [askUser()] },
      {
        id: 'u2',
        role: 'user',
        parts: [{ type: 'text', text: '1. Left or right handed?: Right' }],
      },
    ]
    const wrapper = mount(ChatPanel)
    await nextTick()

    const form = wrapper.get('[data-testid="ask-user-form"]')
    expect(form.find('button[type="submit"]').exists()).toBe(false)
    expect(form.get('[role="radio"][aria-checked="true"]').attributes('value')).toBe('Right')
  })

  it('does not send answers while the assistant is still answering', async () => {
    status.value = 'streaming'
    useSessionStore().createSession()
    messages.value = [
      { id: 'u1', role: 'user', parts: [{ type: 'text', text: 'a mouse' }] },
      { id: 'a1', role: 'assistant', parts: [askUser()] },
    ]
    const wrapper = mount(ChatPanel)
    await nextTick()

    await wrapper.get('[data-testid="ask-user-form"] form').trigger('submit')
    expect(sendMessage).not.toHaveBeenCalled()
  })

  // the model ignores the questions tool and writes them in prose: the thread must not break
  it('renders a reply that wrote its questions as free text, as a plain text part', async () => {
    useSessionStore().createSession()
    messages.value = [
      { id: 'u1', role: 'user', parts: [{ type: 'text', text: 'a mouse' }] },
      {
        id: 'a1',
        role: 'assistant',
        parts: [{ type: 'text', text: 'What is your budget?\nAnd which hand do you use?' }],
      },
    ]
    const wrapper = mount(ChatPanel)
    await nextTick()

    expect(wrapper.text()).toContain('which hand do you use?')
    expect(wrapper.find('[data-testid="ask-user-form"]').exists()).toBe(false)
  })

  it('shows the Empty thread state and no scroller when the session has no messages', async () => {
    useSessionStore().createSession()
    const wrapper = mount(ChatPanel)
    await nextTick()

    expect(wrapper.get('[data-slot="empty"] [data-slot="empty-title"]').text()).toContain(
      'Ask anything.',
    )
    expect(wrapper.find('[data-slot="empty-media"], [data-slot="empty-icon"]').exists()).toBe(true)
    expect(wrapper.find('[data-slot="message-scroller"]').exists()).toBe(false)
  })

  it('threads messages through MessageScroller items, anchoring only user turns', async () => {
    useSessionStore().createSession()
    messages.value = [
      { id: 'u1', role: 'user', parts: [{ type: 'text', text: 'Hello' }] },
      {
        id: 'a1',
        role: 'assistant',
        parts: [
          { type: 'tool-x', state: 'output-available' },
          { type: 'text', text: 'Hi there' },
        ],
      },
    ]
    const wrapper = mount(ChatPanel)
    await nextTick()

    expect(wrapper.get('[data-slot="message-scroller-viewport"]').attributes('aria-label')).toBe(
      'Conversation',
    )
    const items = wrapper.findAll('[data-slot="message-scroller-item"]')
    expect(items.map((item) => item.attributes('data-message-id'))).toEqual(['u1', 'a1'])
    expect(items[0]?.attributes('data-scroll-anchor')).toBe('true')
    expect(items[1]?.attributes('data-scroll-anchor')).toBe('false')
    expect(wrapper.get('[data-slot="message-scroller-content"]').attributes('role')).toBe('log')

    expect(wrapper.get('[data-role="user"] [data-slot="bubble"]').attributes('data-align')).toBe(
      'end',
    )
    expect(wrapper.get('[data-role="user"] [data-slot="bubble-content"]').text()).toBe('Hello')
    expect(wrapper.find('[data-role="assistant"] [data-slot="bubble"]').exists()).toBe(false)
    expect(wrapper.get('[data-slot="message-scroller-button"]')).toBeTruthy()
  })

  it('marks the thread aria-busy while the chat streams', async () => {
    useSessionStore().createSession()
    messages.value = [{ id: 'u1', role: 'user', parts: [{ type: 'text', text: 'Hello' }] }]
    status.value = 'streaming'
    const wrapper = mount(ChatPanel)
    await nextTick()

    expect(wrapper.get('[data-slot="message-scroller-content"]').attributes('aria-busy')).toBe(
      'true',
    )

    status.value = 'ready'
    await nextTick()
    expect(wrapper.get('[data-slot="message-scroller-content"]').attributes('aria-busy')).toBe(
      'false',
    )
  })

  it('re-anchors the scroller to the selected session messages', async () => {
    // prior mounts hydrate async and can persist an auto-created session after their test ends
    await new Promise((resolve) => setTimeout(resolve, 0))
    const database = new SessionDatabase()
    await database.clear()
    await database.create({
      id: 's1',
      title: 'One',
      messages: [{ id: 'u1', role: 'user', parts: [{ type: 'text', text: 'first' }] }],
    })
    await database.create({
      id: 's2',
      title: 'Two',
      messages: [{ id: 'u2', role: 'user', parts: [{ type: 'text', text: 'second' }] }],
    })
    setActivePinia(createPinia())
    const store = useSessionStore()
    mount(ChatPanel)
    await vi.waitFor(() => expect(store.sessions).toHaveLength(2))

    store.selectSession('s1')
    // the mock Chat keeps messages non-reactively, so assert the swap itself:
    // ChatPanel hands the selected session's messages to the Chat that the keyed scroller renders
    const chatMessageIds = () => (messages.value as { id: string }[]).map(({ id }) => id)
    await vi.waitFor(() => expect(chatMessageIds()).toEqual(['u1']))
    store.selectSession('s2')
    await nextTick()
    expect(chatMessageIds()).toEqual(['u2'])

    // a re-mounted keyed provider renders the now-active session's thread
    const remounted = mount(ChatPanel)
    await vi.waitFor(() =>
      expect(
        remounted.findAll('[data-message-id]').map((item) => item.attributes('data-message-id')),
      ).toEqual(['u2']),
    )
  })
})
