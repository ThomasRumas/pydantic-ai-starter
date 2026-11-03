import { describe, expect, it } from 'vitest'
import { reactive, isReactive } from 'vue'
import { serializeSession, type SessionDTO } from './session.dto'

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
})
