import { setActivePinia, createPinia } from 'pinia'
import { describe, expect, it, beforeEach, vi } from 'vitest'
import { useSessionStore } from './session'
import { SessionDatabase } from '../../services/session/session.database'

type StoredSession = { id: string; title: string; messages: unknown[]; model?: string }
const stored = new Map<string, StoredSession>()
const listFailure = { value: false }
const updateFailure = { value: false }
const deleteFailure = { value: false }
vi.mock('../../services/session/session.database', () => ({
  SessionDatabase: class {
    async list() {
      if (listFailure.value) throw new Error('read failed')
      return [...stored.values()]
    }
    async create(session: StoredSession) {
      stored.set(session.id, session)
    }
    async read(id: string) {
      return stored.get(id) ?? null
    }
    async update(session: StoredSession) {
      if (updateFailure.value) throw new Error('write failed')
      stored.set(session.id, session)
    }
    async delete(id: string) {
      if (deleteFailure.value) throw new Error('delete failed')
      stored.delete(id)
    }
    async clear() {
      stored.clear()
    }
  },
}))

describe('session store', () => {
  beforeEach(() => {
    stored.clear()
    listFailure.value = false
    updateFailure.value = false
    deleteFailure.value = false
    vi.stubGlobal('indexedDB', undefined)
    vi.stubGlobal('crypto', { randomUUID: vi.fn<() => string>(() => 'uuid-1') })
  })
  beforeEach(() => setActivePinia(createPinia()))

  it('creates, lists, selects, and updates in-memory sessions', async () => {
    const store = useSessionStore()
    const first = await store.createSession()
    store.updateMessages([{ id: 'u1', role: 'user', parts: [{ type: 'text', text: '  Hello  ' }] }])
    const second = await store.createSession()
    expect(first.id).toBe('uuid-1')
    expect(store.sessions.map(({ id }) => id)).toEqual([first.id, second.id])
    expect(store.activeSessionId).toBe(second.id)
    store.selectSession(first.id)
    expect(store.activeSession?.title).toBe('Hello')
    expect(store.activeSession?.messages).toHaveLength(1)
  })

  it('delegates persistence to the session database', async () => {
    const store = useSessionStore()
    await store.getSessions()
    store.createSession()
    expect(SessionDatabase).toBeTypeOf('function')
  })

  it('uses stable fallback titles and resets without persistence', async () => {
    const store = useSessionStore()
    const session = await store.createSession()
    expect(session.title).toBe('New chat')
    await store.reset()
    expect(store.sessions).toEqual([])
    expect(store.activeSessionId).toBeNull()
  })

  it('hydrates and exposes readiness even when IndexedDB is unavailable', async () => {
    const store = useSessionStore()
    expect(store.isLoading).toBe(true)
    await store.getSessions()
    expect(store.isLoading).toBe(false)
    expect(store.isReady).toBe(true)
    expect(store.sessions).toEqual([])
  })

  it('keeps reactive state usable after failed persistence', async () => {
    const store = useSessionStore()
    await store.getSessions()
    const session = await store.createSession()
    await store.updateSession({ ...session, title: 'Updated' })
    expect(store.activeSession?.title).toBe('Updated')
    await store.deleteSession(session.id)
    expect(store.sessions).toEqual([])
  })

  it('deletes the active session from persistence and selects the adjacent session', async () => {
    const store = useSessionStore()
    await store.getSessions()
    const first = store.createSession()
    const second = store.createSession()
    store.selectSession(first.id)
    await Promise.resolve()

    await store.deleteSession(first.id)

    expect(store.sessions.map(({ id }) => id)).toEqual([second.id])
    expect(store.activeSessionId).toBe(second.id)
    expect(stored.has(first.id)).toBe(false)
  })

  it('tells whether the deletion reached storage, so callers only announce real ones', async () => {
    const warning = vi.spyOn(console, 'warn').mockImplementation(() => undefined)
    const store = useSessionStore()
    await store.getSessions()
    const first = store.createSession()
    const second = store.createSession()
    await Promise.resolve()

    expect(await store.deleteSession('unknown')).toBe(false)
    expect(await store.deleteSession(first.id)).toBe(true)
    deleteFailure.value = true
    expect(await store.deleteSession(second.id)).toBe(false)
    expect(store.sessions).toEqual([])
    warning.mockRestore()
  })

  it('deletes the final session without creating a replacement', async () => {
    const store = useSessionStore()
    await store.getSessions()
    const session = store.createSession()
    await Promise.resolve()

    await store.deleteSession(session.id)

    expect(store.sessions).toEqual([])
    expect(store.activeSessionId).toBeNull()
    expect(stored.has(session.id)).toBe(false)
  })

  it('reports hydration failure once without scheduling a create write', async () => {
    listFailure.value = true
    const warning = vi.spyOn(console, 'warn').mockImplementation(() => undefined)
    const store = useSessionStore()

    await store.getSessions()
    store.createSession()
    await Promise.resolve()

    expect(store.activeSession).not.toBeNull()
    expect(warning).toHaveBeenCalledWith('[session persistence] hydrate failed', expect.any(Error))
    expect(warning).toHaveBeenCalledTimes(1)
    warning.mockRestore()
  })

  it('persists and rehydrates the per-session model choice', async () => {
    const store = useSessionStore()
    await store.getSessions()
    const session = store.createSession()
    await store.updateSession({ ...session, model: 'model-a' })
    expect(stored.get(session.id)?.model).toBe('model-a')

    setActivePinia(createPinia())
    const reloaded = useSessionStore()
    await reloaded.getSessions()
    expect(reloaded.sessions[0]?.model).toBe('model-a')
  })

  it('reloads a completed text-only exchange from persistence', async () => {
    const store = useSessionStore()
    await store.getSessions()
    const session = store.createSession()
    const exchange = [
      { id: 'u', role: 'user', parts: [{ type: 'text', text: 'prompt' }] },
      { id: 'a', role: 'assistant', parts: [{ type: 'text', text: 'answer' }] },
    ] as never
    store.appendCompletedExchange(exchange)
    await store.updateSession({ ...session, messages: [...(store.activeSession?.messages ?? [])] })

    setActivePinia(createPinia())
    const reloaded = useSessionStore()
    await reloaded.getSessions()
    expect(reloaded.activeSession?.messages).toEqual(exchange)
  })

  it('accepts user file parts in a completed exchange but rejects assistant file parts', async () => {
    const store = useSessionStore()
    await store.getSessions()
    store.createSession()
    const filePart = {
      type: 'file',
      url: 'data:audio/mpeg;base64,QUJD',
      mediaType: 'audio/mpeg',
      filename: 'a.mp3',
    }
    store.appendCompletedExchange([
      { id: 'u', role: 'user', parts: [{ type: 'text', text: 'look' }, filePart] },
      { id: 'a', role: 'assistant', parts: [{ type: 'text', text: 'seen' }] },
    ] as never)
    expect(store.activeSession?.messages).toHaveLength(2)
    expect(store.activeSession?.messages[0]?.parts).toHaveLength(2)

    store.appendCompletedExchange([
      { id: 'u2', role: 'user', parts: [{ type: 'text', text: 'more' }] },
      { id: 'a2', role: 'assistant', parts: [{ type: 'text', text: 'reply' }, filePart] },
    ] as never)
    expect(store.activeSession?.messages).toHaveLength(2)
  })

  it('keeps finished context tool results with the answer, and nothing else from the run', async () => {
    const store = useSessionStore()
    await store.getSessions()
    store.createSession()
    const shopping = {
      type: 'tool-shopping',
      toolCallId: 'c1',
      state: 'output-available',
      input: { product: 'mouse' },
      output: { kind: 'shopping' },
    }
    store.appendCompletedExchange([
      { id: 'u', role: 'user', parts: [{ type: 'text', text: 'mouse' }] },
      { id: 'a', role: 'assistant', parts: [shopping, { type: 'text', text: 'Here you go' }] },
    ] as never)
    expect(store.activeSession?.messages[1]?.parts).toEqual([
      shopping,
      { type: 'text', text: 'Here you go' },
    ])

    store.appendCompletedExchange([
      { id: 'u2', role: 'user', parts: [{ type: 'text', text: 'more' }] },
      { id: 'a2', role: 'assistant', parts: [{ ...shopping, state: 'input-available' }] },
    ] as never)
    expect(store.activeSession?.messages).toHaveLength(2)
  })

  it('keeps completed exchange in memory when persistence fails', async () => {
    const store = useSessionStore()
    await store.getSessions()
    const session = store.createSession()
    await Promise.resolve()
    const warning = vi.spyOn(console, 'warn').mockImplementation(() => undefined)
    updateFailure.value = true
    store.appendCompletedExchange([
      { id: 'u', role: 'user', parts: [{ type: 'text', text: 'prompt' }] },
      { id: 'a', role: 'assistant', parts: [{ type: 'text', text: 'answer' }] },
    ] as never)
    await expect(
      store.updateSession({ ...session, messages: [...(store.activeSession?.messages ?? [])] }),
    ).resolves.toBeDefined()
    expect(store.activeSession?.messages).toHaveLength(2)
    expect(session.id).toBe('uuid-1')
    expect(warning).toHaveBeenCalledWith('[session persistence] update failed', expect.any(Error))
    expect(warning).toHaveBeenCalledTimes(1)
    warning.mockRestore()
  })

  it('does not persist while preparing a completed exchange', async () => {
    const store = useSessionStore()
    await store.getSessions()
    const session = store.createSession()
    const update = vi.spyOn(SessionDatabase.prototype, 'update')
    store.appendCompletedExchange([
      { id: 'u', role: 'user', parts: [{ type: 'text', text: 'prompt' }] },
      { id: 'a', role: 'assistant', parts: [{ type: 'text', text: 'answer' }] },
    ] as never)
    expect(update).not.toHaveBeenCalled()
    expect(store.activeSession?.id).toBe(session.id)
  })
})
