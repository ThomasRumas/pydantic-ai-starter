import { describe, expect, it } from 'vitest'
import { cleanOutgoingChatHistory } from './chat-history'

describe('cleanOutgoingChatHistory', () => {
  it('removes client-only reasoning fields while preserving complete multi-turn history', () => {
    const messages = [
      { id: 'u1', role: 'user', parts: [{ type: 'text', text: 'Search' }] },
      {
        id: 'a1',
        role: 'assistant',
        parts: [
          {
            type: 'reasoning',
            text: 'Need research',
            id: 'r1',
            providerMetadata: { openai: {} },
            state: 'done',
          },
          {
            type: 'tool-web_fetch',
            toolCallId: 'tool-1',
            state: 'output-available',
            output: 'result',
          },
          { type: 'text', text: 'Found it.' },
        ],
      },
      { id: 'u2', role: 'user', parts: [{ type: 'text', text: 'Explain it' }] },
    ]

    const firstMessage = messages[0]!
    const assistantMessage = messages[1]!
    const finalMessage = messages[2]!
    const cleaned = cleanOutgoingChatHistory(messages)

    expect(cleaned).toEqual([
      firstMessage,
      {
        ...assistantMessage,
        parts: [
          { type: 'reasoning', text: 'Need research' },
          assistantMessage.parts[1],
          assistantMessage.parts[2],
        ],
      },
      finalMessage,
    ])
    expect(cleaned).not.toBe(messages)
    expect(cleaned[1]?.parts[0]).not.toBe(assistantMessage.parts[0])
  })

  it('leaves protocol-compatible reasoning and unknown parts unchanged', () => {
    const messages = [
      {
        id: 'a1',
        role: 'assistant',
        parts: [
          { type: 'reasoning', text: 'Already compatible' },
          { type: 'future-part', futureData: { enabled: true } },
        ],
      },
    ]

    expect(cleanOutgoingChatHistory(messages)).toEqual(messages)
  })
})
