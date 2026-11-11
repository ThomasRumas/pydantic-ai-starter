import { describe, expect, it } from 'vitest'
import { reactive, isReactive } from 'vue'
import { fromDTO, serializeSession, type SessionDTO } from './session.dto'

describe('session DTO serialization', () => {
  it('unwraps reactive sessions and deep-clones message data', () => {
    const source = reactive<SessionDTO>({
      id: 'session-1',
      title: 'Chat',
      messages: [{ id: 'user-1', role: 'user', parts: [{ type: 'text', text: 'Hello' }] }],
    } as SessionDTO)

    const serialized = serializeSession(source)

    expect(isReactive(serialized)).toBe(false)
    expect(isReactive(serialized.messages)).toBe(false)
    expect(serialized).toEqual(source)
    expect(serialized).not.toBe(source)
    expect(serialized.messages).not.toBe(source.messages)
    expect(serialized.messages[0]).not.toBe(source.messages[0])
    expect(serialized.messages[0]?.parts).not.toBe(source.messages[0]?.parts)

    ;(source.messages[0]!.parts[0] as { text: string }).text = 'Changed'
    expect(serialized.messages[0]?.parts[0]).toEqual({ type: 'text', text: 'Hello' })
  })

  it('round-trips the optional per-session model through serialize and fromDTO', () => {
    const source = reactive<SessionDTO>({
      id: 'session-1',
      title: 'Chat',
      messages: [],
      model: 'model-a',
    } as SessionDTO)

    const serialized = serializeSession(source)

    expect(serialized.model).toBe('model-a')
    expect(fromDTO(serialized)?.model).toBe('model-a')
  })
})

describe('fromDTO model passthrough', () => {
  const base = { id: 's', title: 'Chat', messages: [] }

  it('keeps a non-empty string model', () => {
    expect(fromDTO({ ...base, model: 'model-a' })?.model).toBe('model-a')
  })

  it.each([
    [undefined],
    [''],
    [42],
    [null],
    [{ model: 'nested' }],
    [['array']],
  ])('drops the unusable model value %j to undefined', (model) => {
    expect(fromDTO({ ...base, model })?.model).toBeUndefined()
  })

  it('loads pre-model records without the key at all', () => {
    const legacy = fromDTO(base)
    expect(legacy).not.toBeNull()
    expect(legacy?.model).toBeUndefined()
    expect(Object.keys(legacy ?? {})).not.toContain('model')
  })
})
