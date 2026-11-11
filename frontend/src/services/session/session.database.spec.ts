import 'fake-indexeddb/auto'
import { beforeEach, describe, expect, it, vi } from 'vitest'
import { SessionDatabase } from './session.database'
import { reactive } from 'vue'
import type { SessionDTO } from './session.dto'

describe('SessionDatabase', () => {
  beforeEach(async () => {
    vi.unstubAllGlobals()
    await new SessionDatabase().clear()
  })

  it('rejects when IndexedDB is unavailable', async () => {
    vi.stubGlobal('indexedDB', undefined)
    await expect(new SessionDatabase().list()).rejects.toThrow('IndexedDB unavailable')
  })

  it('serializes reactive data before create and update', async () => {
    const database = new SessionDatabase()
    const session = reactive<SessionDTO>({
      id: 'session-1',
      title: 'Chat',
      messages: [{ id: 'user-1', role: 'user', parts: [{ type: 'text', text: 'Hello' }] }],
    } as SessionDTO)

    await database.create(session)
    ;(session.messages[0]!.parts[0] as { text: string }).text = 'Updated'
    await database.update(session)

    const stored = await database.read(session.id)
    expect(stored?.messages[0]?.parts[0]).toEqual({ type: 'text', text: 'Updated' })
    expect(stored?.messages).not.toBe(session.messages)
    expect(stored?.messages[0]).not.toBe(session.messages[0])
  })

  it('round-trips the per-session model through IndexedDB', async () => {
    const database = new SessionDatabase()
    await database.create({ id: 'model-1', title: 'Chat', messages: [], model: 'model-a' })
    await database.update({ id: 'model-1', title: 'Chat', messages: [], model: 'model-b' })

    expect((await database.read('model-1'))?.model).toBe('model-b')
  })

  it('reads records stored without a model as undefined', async () => {
    const database = new SessionDatabase()
    await database.create({ id: 'legacy-1', title: 'Old chat', messages: [] })

    const stored = await database.read('legacy-1')
    expect(stored).not.toBeNull()
    expect(stored?.model).toBeUndefined()
  })

  it('exposes classical CRUD and collection operations', () => {
    const database = new SessionDatabase()
    expect(database.create).toBeTypeOf('function')
    expect(database.read).toBeTypeOf('function')
    expect(database.update).toBeTypeOf('function')
    expect(database.delete).toBeTypeOf('function')
    expect(database.list).toBeTypeOf('function')
    expect(database.clear).toBeTypeOf('function')
  })
})
